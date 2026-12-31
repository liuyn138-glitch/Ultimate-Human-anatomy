"""Read-only audit of aggregate PR21 tables. No images, execution of remote code, or identifiers emitted."""
import argparse
from collections import Counter
from hashlib import sha256
import json
import math
from pathlib import Path
import statistics
import subprocess

from tools.compare_release import check_suite

REVISION = "c13bb0775bc8a62d8fbc103c99d6efd1945ce75d"
UNIT = 133.322387415e6


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def flagged(raw):
    """Count invalid JSON tokens explicitly. Missing fields cannot enter the integration."""
    found = Counter()

    def marker(s):
        found[s] += 1
        return None

    obj = json.loads(raw, parse_constant=marker)
    return obj, dict(found)


def audit(checkout, replay):
    folder = "reports/claude/results/"
    def blob(name):
        return subprocess.check_output(["git", "-C", checkout, "show", REVISION+":"+folder+name])
    files = {key: blob(key) for key in ("r4.json", "r4_courses.json", "vmtk.json", "r4_reproduction.json")}
    report, defects = flagged(files["r4.json"])
    courses, missing = flagged(files["r4_courses.json"])
    vmtk, unexpected = flagged(files["vmtk.json"])
    require(not unexpected, "non-finite VMTK entry")
    check_suite(json.loads(files["r4_reproduction.json"]), "r4", complete=True)
    local = json.loads((replay/"reproduction.json").read_bytes())
    try:
        check_suite(local, "r4", complete=True)
    except ValueError as e:
        rejected = str(e)
    else:
        rejected = None
    require(local["unit_tests"] == 162 and local["unit_tests_skipped"] == 0 and
            local["stages"]["unit/test_lumen"]["tests"] == 14 and
            local["stages"]["unit/test_lumen"]["status"] == "PASS" and rejected, "unexpected replay")
    checks = {q["id"]: q for q in report["experiments"]}
    rows = checks["R4-8"]["vessels"]
    ref = {(v["case"], v["vessel"]): v for v in rows}
    cross = {(v["case"], v["vessel"]): v for v in vmtk["rows"]}
    require(len(courses) == 12 and len(rows) == len(ref) == len(cross) == len(vmtk["rows"]) == 24
            and set(ref) == set(cross), "course or cross-check coverage")
    sides, missing_fields, retained_missing = Counter(), Counter(), Counter()
    maxima, gaps, relative, used = Counter(), [], [], set()
    count, positions = 0, 0
    for subject in courses:
        for v in subject["vessels"]:
            key = subject["case"], v["vessel"]
            require(key not in used, "duplicate entry")
            used.add(key)
            expected = ref[key]
            sides[key[1]] += 1
            segment = v["main"]
            all_rows = segment["rows"]
            part = all_rows[segment["first"]:segment["last"]]
            for subset, tally in ((all_rows, missing_fields), (part, retained_missing)):
                for state in subset:
                    tally.update(k for k, value in state.items() if value is None)
            count += len(part)
            positions += len(all_rows)
            require(len(part) > 1 and all(s["ok"] and s["fit"] and 0 < s["fit"] < math.inf for s in part),
                    "invalid primary fit")
            require(all(b["s"]-a["s"] == 1 for a, b in zip(part, part[1:])), "spacing")
            rs = [s["fit"]*.001 for s in part]
            # Centre convention: N bins of width 1 mm, with 0.5 mm beyond each endpoint.
            # Alternative: integrate only between first and last station.
            radius = statistics.fmean(rs)
            resist = [.001*8*.004/(math.pi*r**4*UNIT) for r in rs]
            inertia = [.001*1060/(math.pi*r**2*UNIT) for r in rs]
            end_dist = math.fsum(math.dist(a["position"], b["position"]) for a, b in zip(part, part[1:]))
            gaps.append((len(rs)-end_dist)/len(rs))
            relative.append((resist[0]+resist[-1])/(2*math.fsum(resist)))
            metrics = dict(length_mm=len(rs), mean_radius_mm=1000*radius, smallest_radius_mm=1000*min(rs),
                           resistance_mmHg_s_ml=math.fsum(resist), inertance_mmHg_s2_ml=math.fsum(inertia),
                           resistance_from_mean_radius=.001*len(rs)*8*.004/(math.pi*radius**4*UNIT))
            for label, value in metrics.items():
                error = abs(expected[label]/value-1)
                require(error < 1e-10, "table discrepancy in "+label)
                maxima[label] = max(maxima[label], error)
    require(used == set(ref), "missing comparison")
    x = [r["inscribed_mm"] for r in vmtk["rows"]]
    y = [r["same_level_mm"] for r in vmtk["rows"]]
    corr = statistics.correlation(x, y)
    require(abs(corr-vmtk["correlation"]) < 1e-12, "correlation")
    def summary(items):
        return dict(low=min(items), median=statistics.median(items), high=max(items))
    return dict(cloud_commit=REVISION, sha256={k: sha256(b).hexdigest() for k, b in files.items()},
                cloud_profile_complete=True, local_omissions=local["not_run"], strict_rejection=rejected,
                local_unit_tests=local["unit_tests"], local_skips=local["unit_tests_skipped"],
                strict_json_failure=dict(r4=defects, r4_courses=missing), fields=dict(missing_fields),
                fields_in_used_rows=dict(retained_missing), human_review=report["human_review"],
                cloud_statuses={k: q["status"] for k, q in checks.items()}, groups=len(courses),
                labels=dict(sides), total_stations=positions, primary_stations=count,
                recomputed_quantities=len(maxima)*len(ref), maximum_relative_difference=dict(maxima),
                vmtk_table_pearson=corr, centre_to_centre_chord_length_fractional_reduction=summary(gaps),
                trapezoid_resistance_fractional_reduction=summary(relative),
                images_replayed=False, clinical_validation=False, vmtk_replayed=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("checkout", "replay", "out"):
        parser.add_argument("--"+name, type=Path, required=True)
    args = parser.parse_args()
    obj = audit(args.checkout, args.replay)
    with args.out.open("x", encoding="utf-8", newline="\n") as f:
        json.dump(obj, f, indent=2, ensure_ascii=False, sort_keys=True, allow_nan=False)
        f.write("\n")
