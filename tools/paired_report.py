"""Assemble the locked 3-level end-plane comparison. Does not accept a reader's decisions."""
import argparse
import csv
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from hh.atlas import sha
from research.renal_lumen.pairing import MENU, SCALE
from research.renal_lumen.ports import read, record, check_meta
from research.renal_lumen.surfaces import require
from research.renal_lumen.trunks import TARGETS
from tools.paired_ends import LOCK
from tools.compare_port_reviews import LABELS

SOURCES = ("coarse", "standard", "fine", "contacts", "volumes", "support")
LEVELS = ((13, 48), (25, 96), (49, 192))
WATCH = dict(LRA="FJ3477", RRA="FJ3577", LRV="FJ2046", RRV="FJ3578")
KEYS = [(s, i, j) for s in TARGETS for i in range(15) for j in range(15)]
DATA = ROOT / "reports/codex/lumen/pairs"
APP = ROOT / "research/port_review"


def check_row(row):
    require(row["min_end_margin_mm"] > 0 and row["area_closure"] < 1e-10 and
            row["volume_mm3"] > 0 and row["reference_mm3"] > 0 and
            len(row["cap_mm2"]) == 2 and min(row["cap_mm2"]) > 0, "geometry values")
    require(not row["self_hits"] and row["separated"] is (not row["conflicts"]),
            "unexpected self-contact or inconsistent outcome")
    if row["separated"]:
        require(row["watch_gap_mm"] is not None and row["watch_gap_mm"] > 0, "distance missing")
    else:
        require(row["watch_gap_mm"] is None and set(row["conflicts"]) == {WATCH[row["segment"]]},
                "unexpected conflict - revise presentation")
        hit = row["conflicts"][WATCH[row["segment"]]]
        require(hit["state"] == "intersect" and set(hit["hits"]) == {"crossing"} and
                hit["hits"]["crossing"] > 0, "unexpected intersection category")
    expected = row["volume_mm3"] / (SCALE ** 2 * row["reference_mm3"]) - 1
    require(abs(expected - row["relative_volume_change_from_scaled_source"]) < 1e-12, "volume drift")


def validate(data, labels):
    check_meta(labels)
    for key, level in zip(SOURCES[:3], LEVELS, strict=True):
        b = data[key]
        require(b["ports_sha256"] == LOCK and b["watch"] == WATCH and b["units"] == "mm"
                and (b["stations"], b["samples"]) == level and b["scale"] == SCALE and
                b["menu"] == list(map(list, MENU)), "wrong sweep batch")
    require(data["volumes"]["ports_sha256"] == LOCK, "different VTK batch")
    for key in SOURCES[:-1]:
        rows = data[key]["rows"]
        require([(r["segment"], r["inlet"], r["outlet"]) for r in rows] == KEYS,
                "missing, duplicate or out-of-order pair")
    for key in SOURCES[:3]:
        for row in data[key]["rows"]:
            check_row(row)
    s = data["support"]
    require(s["ports_sha256"] == LOCK and s["inlet"] == "FJ3577" and s["neighbor"] == "FJ3578"
            and s["outlet_option"] == 0 and s["step_mm"] == .001 and s["scale"] == SCALE
            and [r["option"] for r in s["rows"]] == [0, *range(7, 15)], "support run")
    for r in s["rows"]:
        require(r["tilt"] == list(MENU[r["option"]]) and r["shift_mm"] < 0 and
                [(d["stations"], d["samples"]) for d in r["details"]] == list(LEVELS),
                "wrong support planes")
        for d in r["details"]:
            require(d["minus"]["state"] == "intersect" and d["minus"]["hits"] > 0 and
                    d["minus"]["plane_offset_mm"] > 0 > d["plus"]["plane_offset_mm"] and
                    d["plus"]["state"] == "separate" and d["plus"]["hits"] == 0 and
                    d["cap_interior_gap_mm"] > 0 and d["peak_plane_error_mm"] < 1e-8,
                    "unconfirmed support point")


def classify(row):
    if not row["separated"]:
        return "crossing"
    return "under_0.1" if row["watch_gap_mm"] < .1 else "at_least_0.1"


def hits(row):
    return sum(sum(t["hits"].values()) for t in row["conflicts"].values())


def comparison(data, labels):
    validate(data, labels)
    base = {s["id"]: s["proxy"]["signed_volume"] for s in labels["segments"]}
    report = []
    checks = []
    for a, b, c, t, v in zip(*(data[k]["rows"] for k in SOURCES[:-1]), strict=True):
        source = b["reference_mm3"]
        require(all(abs(r["reference_mm3"] - source) < 1e-8 for r in (a, c)), "different cut")
        require(t["tested"] == 11 and t["pairs"] >= t["hits"] == hits(b), "contact disagreement")
        e4, e8 = (abs(v[q] / source - 1) for q in ("q4_mm3", "q8_mm3"))
        require(max(e4, e8) < 1e-8 and v["sections"] > 0, "volume disagreement")
        k, i, j = b["segment"], b["inlet"], b["outlet"]
        if i == j == 0:
            require(abs(b["volume_mm3"] - base[k]) < 1e-8, "baseline changed")
        entry = dict(segment=k, inlet=i, outlet=j, watch=WATCH[k],
                     source_mm3=source, volume_mm3=b["volume_mm3"],
                     volume_relative_to_base=b["volume_mm3"] / base[k] - 1,
                     cap_in_mm2=b["cap_mm2"][0], cap_out_mm2=b["cap_mm2"][1],
                     separation_agrees=len({r["separated"] for r in (a, b, c)}) == 1,
                     band_agrees=len({classify(r) for r in (a, b, c)}) == 1,
                     q4_relative_error=e4, q8_relative_error=e8)
        for key, row in zip(SOURCES[:3], [a, b, c], strict=True):
            entry[key + "_status"] = classify(row)
            entry[key + "_gap_mm"] = row["watch_gap_mm"]
            entry[key + "_hits"] = hits(row)
            entry[key + "_volume_error"] = row["relative_volume_change_from_scaled_source"]
        report.append(entry)
        checks.append(t)
    stats = dict(trials=len(report), separations_differ=sum(not r["separation_agrees"] for r in report),
                 bands_differ=sum(not r["band_agrees"] for r in report),
                 direct_comparisons=sum(t["tested"] for t in checks),
                 candidate_pairs=sum(t["pairs"] for t in checks),
                 intersecting_pairs=sum(t["hits"] for t in checks),
                 recuts=sum(v["sections"] for v in data["volumes"]["rows"]),
                 q4_relative_max=max(v["q4_relative_error"] for v in report),
                 q8_relative_max=max(v["q8_relative_error"] for v in report), by_segment={})
    for name in TARGETS:
        group = [r for r in report if r["segment"] == name]
        segment = stats["by_segment"][name] = dict(watch=WATCH[name])
        for key in SOURCES[:3]:
            gaps = [r[key + "_gap_mm"] for r in group if r[key + "_status"] != "crossing"]
            segment[key] = dict(intersecting=225-len(gaps), separated_below_0p1mm=sum(x < .1 for x in gaps),
                                min_gap_mm=min(gaps), max_gap_mm=max(gaps),
                                max_relative_volume_error=max(abs(r[key + "_volume_error"]) for r in group))
        segment["max_abs_gap_change_mm"] = [
            max(abs(r[u + "_gap_mm"] - r[w + "_gap_mm"]) for r in group
                if all(r[l + "_gap_mm"] is not None for l in (u, w)))
            for u, w in (("coarse", "standard"), ("standard", "fine"))]
    return report, stats


def inputs(folder):
    files = {k: folder / (k + ".json") for k in SOURCES}
    data = {k: read(p) for k, p in files.items()}
    require(sha(LABELS) == LOCK and
            data["contacts"]["study_sha256"] == sha(files["standard"]) and
            data["contacts"]["predicate_sha256"] == sha(ROOT / "validation/self_intersection.py"),
            "wrong study or predicate")
    rows, summary = comparison(data, read(LABELS))
    summary["sources"] = {k: sha(p) for k, p in files.items()}
    summary["ports_sha256"] = LOCK
    return rows, summary, data["support"]["rows"]


def plane_diagnostic(folder, summary):
    import numpy as np
    from research.renal_lumen.overlap import exact_intersection, fan_intersection
    from research.renal_lumen.rings import polygon

    path = folder / "caps.json"
    study = read(path)
    require(study["ports_sha256"] == LOCK and study["segment"] == "RRV" and
            study["option"] == 1 and study["neighbor"] == "FJ3578" and
            study["scale"] == SCALE, "wrong failure trace")
    for key, level, checks in zip(SOURCES[:3], LEVELS, study["cap_checks"], strict=True):
        require(checks["source_sha256"] == summary["sources"][key] and
                checks["samples"] == level[1] and checks["caps"] == 120 and
                checks["references"] == 11 and checks["rejected"] == 15 and
                checks["checked_pairs"] == 900 and not checks["missed"] and not checks["extra"],
                "invalid single-cap screen")
        f, = checks["failures"]
        require((f["segment"], f["role"], f["option"]) == ("RRV", "IN", 1) and
                f["conflicts"]["FJ3578"]["state"] == "intersect", "different counterexample")
    trace = study["overlay"]
    other = np.array(trace["other_uv_mm"])
    for level, opt, checks in zip(LEVELS, trace["levels"], study["cap_checks"], strict=True):
        trial = np.array(opt["cap_uv_mm"])
        tested = exact_intersection(trial, other)
        require(opt["samples"] == level[1] == len(trial) and len(tested["crossings_mm"]) == 2 and
                len(tested["overlap_mm"]) == 1 and
                all(tested[k] == opt[k] for k in tested), "incorrect overlap polygon")
        area = tested["area_mm2"]
        require(abs(polygon(trial)[0] - opt["cap_area_mm2"]) < 1e-9 and
                abs(checks["failures"][0]["area_mm2"] - opt["cap_area_mm2"]) < 1e-9 and
                abs(area - fan_intersection(trial, other)) < 1e-9 and
                abs(area - opt["clipped_fan_mm2"]) < 1e-9 and
                abs(area / polygon(trial)[0] - opt["fraction_cap"]) < 1e-10 and
                abs(area / polygon(other)[0] - opt["fraction_other"]) < 1e-10,
                "unexpected planar area")
    summary["sources"]["caps"] = sha(path)
    return trace


def overlay_svg(trace):
    """Measured plane in millimetres. The same scale applies to both axes."""
    def uv(x, y):
        require(abs(x) < 3.5 and abs(y) < 3.5, "plot range")
        return f"{190 + x * 48:.5f},{181 - y * 48:.5f}"

    def path(xy, color, fill="none", rest=""):
        commands = "M" + " L".join(uv(*p) for p in xy) + " Z"
        return f'<path d="{commands}" stroke="{color}" fill="{fill}" {rest}/>'

    lines = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 380 370" role="img" '
        'aria-label="右肾静脉入口负向平移两毫米，封口和 FJ3578 截面的交叠">',
        '<defs><pattern id="lines" width="7" height="7" patternUnits="userSpaceOnUse">'
        '<rect width="7" height="7" fill="#ffeac7"/><path d="M0 7L7 0" stroke="#dc8c21" stroke-width="1.7"/>'
        '</pattern></defs>',
        '<rect x="0.5" y="0.5" width="379" height="369" rx="10" fill="#f7fafb" stroke="#d8e4e7"/>'
    ]
    for i in range(-3, 4):
        x, y = 190 + 48 * i, 181 - 48 * i
        stroke = "#c5d7da" if not i else "#e0e9eb"
        lines.append(f'<path d="M{x} 15V339M18 {y}H362" stroke="{stroke}"/>')
    current = trace["levels"][1]
    lines.extend([
        path(trace["source_uv_mm"], "#738596", rest='stroke-width="1.5" stroke-dasharray="5 4"'),
        path(current["cap_uv_mm"], "#006a68", "#c6ebe5", 'stroke-width="2.5"'),
        path(trace["other_uv_mm"], "#ae3536", "#f6d6d4", 'stroke-width="2.2"'),
        path(current["overlap_mm"][0], "#a86104", 'url(#lines)', 'stroke-width="1.4"'),
    ])
    for p in current["crossings_mm"]:
        x, y = uv(*p).split(",")
        lines.append(f'<circle cx="{x}" cy="{y}" r="4.6" fill="#142f42" stroke="white" stroke-width="1.8"/>')
    lines.extend(['<path d="M25 343V350H73V343" stroke="#152e3d" stroke-width="2" fill="none"/>',
                  '<g font-family="Segoe UI,sans-serif" font-size="13" font-weight="600" fill="#30495b">'
                  '<text x="81" y="353">1 mm</text><text x="198" y="20">+V</text>'
                  '<text x="349" y="173">+U</text><text x="282" y="353">RRV_IN</text></g>',
                  '</svg>'])
    return "\n".join(lines) + "\n"

def application(rows, stats, support, trace):
    # Include only public numerical results. No identities or reader decisions.
    require(stats["separations_differ"] == stats["bands_differ"] == 0,
            "explain mixed classifications before displaying a single label")
    by_name = {}
    for k, fj in TARGETS.items():
        compact = []
        for row in rows:
            if row["segment"] == k:
                compact.append([row["volume_mm3"], row["volume_relative_to_base"],
                                row["source_mm3"], row["cap_in_mm2"], row["cap_out_mm2"],
                                [[row[level+"_gap_mm"], row[level+"_hits"], row[level+"_volume_error"]]
                                 for level in SOURCES[:3]]])
        by_name[k] = dict(fj=fj, watch=WATCH[k], cells=compact)
    payload = dict(data=by_name, menu=MENU, tag=LOCK, pairs=stats["direct_comparisons"],
                   cuts=stats["recuts"], support={str(r["option"]): [r["shift_mm"], r["support_v"]]
                                                for r in support})
    payload["overlay"] = [[r["samples"], r["area_mm2"], r["cap_area_mm2"], r["fraction_cap"]]
                          for r in trace["levels"]]
    pack = json.dumps(payload, ensure_ascii=True, separators=(",", ":"), allow_nan=False)
    require("<" not in pack and len(pack) < 2_000_000, "unexpected data")
    template = (APP / "pair-template.html").read_text(encoding="utf-8")
    for field, content in (
            ("__CUT__", overlay_svg(trace)),
            ("__CSS__", (APP / "pair-style.css").read_text(encoding="utf-8")),
            ("__MODEL__", pack),
            ("__JS__", (APP / "pair-app.js").read_text(encoding="utf-8"))):
        require(template.count(field) == 1, "missing template field")
        template = template.replace(field, content.rstrip())
    return template


def write(folder, out):
    results, summary, support = inputs(folder)
    trace = plane_diagnostic(folder, summary)
    html = application(results, summary, support, trace)
    out.mkdir(exist_ok=True, parents=True)
    csv_path = out / "trials.csv"
    page_path = out / "paired-ends.html"
    svg_path = out / "cut.svg"
    require(not any(p.exists() for p in (csv_path, page_path, svg_path, out / "metrics.json")), "fresh outputs")
    with svg_path.open("x", newline="\n", encoding="utf-8") as stream:
        stream.write(overlay_svg(trace))
    summary["svg_sha256"] = sha(svg_path)
    with csv_path.open("x", newline="", encoding="utf-8") as stream:
        table = csv.DictWriter(stream, fieldnames=list(results[0]), lineterminator="\n")
        table.writeheader()
        table.writerows(results)
    with page_path.open("x", newline="\n", encoding="utf-8") as stream:
        stream.write(html)
    summary["table_sha256"] = sha(csv_path)
    summary["html_sha256"] = sha(page_path)
    record(out / "metrics.json", summary)
    print(summary["trials"], "geometries per sampling level", summary["recuts"], "VTK cuts")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--input", type=Path, default=DATA)
    cli.add_argument("--out", type=Path, required=True)
    opts = cli.parse_args()
    write(opts.input, opts.out)
