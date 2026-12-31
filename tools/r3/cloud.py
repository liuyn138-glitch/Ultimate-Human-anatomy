"""Read-only audit of a pinned PR, its isolated local replay and the official reference data.

Does not execute, import, fetch or alter any cloud files. The PR must be reviewed
separately before a user supplies its replay. No claim of release acceptance.
"""
import argparse
from hashlib import sha256
import math
from pathlib import Path
import subprocess

import numpy as np

from tools.compare_release import check_suite
from .origins import archive, SPEC
from hh.pulse.boileau import sources
from hh.pulse.cases import read, write
from hh.pulse.physics import require


def differences(x, y, path=""):
    if isinstance(x, dict):
        require(isinstance(y, dict) and set(x) == set(y), "structure mismatch "+path)
        for key in x:
            yield from differences(x[key], y[key], path+"/"+key)
    elif isinstance(x, list):
        for i, (a, b) in enumerate(zip(x, y, strict=True)):
            yield from differences(a, b, path+"/"+str(i))
    elif type(x) in (float, int):
        require(type(y) in (float, int) and math.isfinite(x) and math.isfinite(y), "non-number "+path)
        yield path, abs(x-y), x, y
    else:
        require(x == y, "nonnumeric discrepancy "+path)


def inspect(checkout, replay, origins, data):
    spec = read(SPEC)

    def git(*args):
        return subprocess.check_output(["git", "-C", str(checkout), *args], encoding="utf-8").strip()

    tip = git("rev-parse", "HEAD")
    require(tip == spec["cloud_commit"] and not git("status", "--porcelain", "--", "validation",
                                                   "reports/claude", "viewer"), "unexpected checkout")
    home = checkout/"reports/claude/results"
    cloud = read(home/"r3_reproduction.json")
    check_suite(cloud, "r3", complete=True)
    local = read(replay/"reproduction.json")
    # Test counts and stage results alone do not close an asset or solver omission.
    try:
        check_suite(local, "r3", complete=True)
        denial = None
    except ValueError as exc:
        denial = str(exc)
    units = {name: r for name, r in local["stages"].items() if name.startswith("unit/")}
    require(set(units) == {k for k in cloud["stages"] if k.startswith("unit/")} and
            all(r["status"] == "PASS" and r["exit"] == r["skipped"] == 0
                and r["tests"] == cloud["stages"][k]["tests"] for k, r in units.items()),
            "unit results differ")
    published = home/"r3.json"
    repeated = replay/"r3/r3.json"
    doc = read(repeated)
    changes = list(differences(read(published), doc))
    by_id = {e["id"]: e for e in doc["experiments"]}
    require(set(by_id) == {f"R3-{i}" for i in range(1, 10)} and
            all(e["status"] == "PASS" for e in by_id.values()), "missing or failed study")
    store = checkout/"validation/data/boileau2015.json"
    ref = read(store)["cases"]
    items = {"carotid": next(r for r in sources() if r["name"].startswith("Benchmark2")),
             "aorta": spec["secondary_input"]}
    problems, observation, official = [], {}, {}
    for name, code in (("carotid", "R3-8"), ("aorta", "R3-9")):
        signals = archive(data, items[name], spec[name]["n"])["3D"][:, 1:]
        q = ref[name]
        dt = spec[name]["candidate_ms"]
        require(round(q["offset_s"]*1000) == dt, "different offset")
        official[name] = {}
        for i, key in enumerate(("p", "q", "dr", "dp")):
            official[name][key] = float(np.max(abs(signals[:, i]-q["reference"][key])))
            for j, scheme in enumerate(("DCG", "LCG", "FEM", "FVM", "McC", "STM")):
                for metric, values in q["published"][key].items():
                    other = spec["paper"][name]["values_pct"][scheme][key][metric.upper()]
                    if other != values[j]:
                        problems.append(dict(case=name, scheme=scheme, field=key, metric=metric,
                                             author_copy_pct=other, cloud_pct=values[j]))
    recomputed = np.genfromtxt(origins/"B-exploratory.csv", delimiter=",", skip_header=1)
    for i, name in enumerate(("p", "q", "dr", "dp")):
        a = recomputed[:, i+1]
        b = np.array(by_id["R3-8"]["curves"][name])
        observation[name] = dict(cloud_RMS_pct=by_id["R3-8"]["errors"][name]["rms"],
                                 codex_RMS_pct=read(origins/"origins.json")["exploratory"]["errors_pct"][name]["RMS"],
                                 max_abs=float(abs(a-b).max()), rms_abs=float(np.sqrt(np.mean((a-b)**2))),
                                 unit=("kPa", "mL/s", "mm", "kPa")[i])
    fingerprint = lambda path: sha256(path.read_bytes()).hexdigest()
    return dict(cloud_sha=tip, cloud_tests=cloud["unit_tests"], cloud_profile_complete=True,
                replay_tests=local["unit_tests"], skipped=local["unit_tests_skipped"],
                local_summary=local["verdict"], local_omissions=local["not_run"],
                local_atlas_stage=local["stages"]["atlas"]["status"], local_complete_rejection=denial,
                measurements=len(changes), changed=sum(bool(c[1]) for c in changes),
                largest_abs_difference=max(changes, key=lambda row: row[1]),
                matched_study_ids=sorted(by_id), submitted_r3_sha256=fingerprint(published),
                isolated_replay_r3_sha256=fingerprint(repeated), same_bytes=published.read_bytes() == repeated.read_bytes(),
                submitted_benchmark_sha256=fingerprint(store), official_3D_max_abs_diff=official,
                author_copy_discrepancies=problems, carotid_56ms_comparison=observation,
                release_assessed=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("checkout", "replay", "origins", "data", "out"):
        parser.add_argument("--"+key, type=Path, required=True)
    args = parser.parse_args()
    result = inspect(args.checkout, args.replay, args.origins, args.data)
    write(args.out, result)
