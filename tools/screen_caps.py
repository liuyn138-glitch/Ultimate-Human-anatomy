"""Check every isolated cap before lofting. Measure the right-vein counterexample."""
import argparse
from pathlib import Path
import sys
from zipfile import ZipFile

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from hh.atlas import ARCHIVE, sha
from research.renal_lumen.cuts import section
from research.renal_lumen.overlap import exact_intersection, fan_intersection
from research.renal_lumen.ports import read, record
from research.renal_lumen.rings import polygon, resample, transport, simple, cross2
from research.renal_lumen.surfaces import require
from research.renal_lumen.trunks import TARGETS, SCALE
from tools.paired_ends import LOCK, prepare
from tools.paired_contacts import Surface, blocks, enclosed, triangles_meet
from tools.reopen_ports import original, recut, check_lines


def cap(end, samples):
    o, n = end.plane.origin, end.plane.axis
    basis = transport(n[None])[0]
    source = (end.xyz - o) @ basis.T
    _, c = polygon(source)
    xy = resample(c + SCALE * (source - c), samples)
    simple(xy)
    area, center = polygon(xy)
    points = np.vstack((xy, center)) @ basis + o
    indices = np.arange(samples)
    faces = np.stack((np.full(samples, samples), indices, (indices + 1) % samples), axis=1)
    require((cross2(xy - center, np.roll(xy, -1, axis=0) - center) > 0).all(),
            "invalid cap triangulation")
    return Surface(points, faces), area


def conflicts(disc, sources, owner):
    hit = {}
    for fj, other in sources.items():
        count = 0
        if not ((disc.lo > other.hi).any() or (other.lo > disc.hi).any()):
            for left, right in blocks(disc, other):
                count += sum(triangles_meet(disc.t[i], other.t[j], disc.n[i], other.n[j])
                             for i, j in zip(left, right, strict=True))
        if count:
            hit[fj] = dict(state="intersect", hits=count)
        elif enclosed(disc, other) != (fj == owner):
            hit[fj] = dict(state="outside" if fj == owner else "inside", hits=0)
    return hit


def measure(region, end, raw):
    p, n = end.plane.origin, end.plane.axis
    basis = transport(n[None])[0]
    neighbour = section(region["FJ3578"], p, n)
    source = section(region["FJ3577"], p, n)
    origin = source.center
    uv = lambda xyz: (xyz - origin) @ basis.T
    rows = []
    with ZipFile(raw / ARCHIVE) as z:
        errors = {}
        for fj, r in (("FJ3577", source), ("FJ3578", neighbour)):
            _, _, poly = original(z, fj)
            points, area = recut(poly, p, n)
            d = check_lines({"coordinates_mm": r.xyz}, points)
            require(abs(area - r.area) < 1e-9, "section area mismatch")
            errors[fj] = d
    other = uv(neighbour.xyz)
    for k in (48, 96, 192):
        disk, area = cap(end, k)
        outline = uv(disk.xyz[:-1])
        exact = exact_intersection(outline, other)
        cross_check = fan_intersection(outline, other)
        require(0 < exact["area_mm2"] < min(area, neighbour.area) and
                abs(exact["area_mm2"] - cross_check) < 1e-10 and
                len(exact["crossings_mm"]) == 2 and len(exact["overlap_mm"]) == 1,
                "review projected overlap")
        rows.append(dict(samples=k, cap_area_mm2=area, cap_uv_mm=outline.tolist(),
                         clipped_fan_mm2=cross_check, fraction_cap=exact["area_mm2"] / area,
                         fraction_other=exact["area_mm2"] / neighbour.area, **exact))
    return dict(origin_mm=origin.tolist(), basis=basis.tolist(), forward=n.tolist(),
                source_uv_mm=uv(source.xyz).tolist(), source_area_mm2=source.area,
                other_uv_mm=other.tolist(), other_area_mm2=neighbour.area,
                max_vtk_error_mm=errors, levels=rows)


def run(folder, raw, results, out):
    require(not out.exists(), "use a fresh path")
    region, tasks = prepare(folder, raw)
    sources = {k: Surface(m.xyz, m.faces) for k, m in region.items()}
    study = []
    for key, samples in (("coarse", 48), ("standard", 96), ("fine", 192)):
        original_results = read(results / (key + ".json"))
        require(original_results["ports_sha256"] == LOCK and original_results["samples"] == samples,
                "different study")
        disc_tests = {}
        for name, fj in TARGETS.items():
            _, pair, _ = tasks[name]
            for role, options in zip(("IN", "OUT"), pair, strict=True):
                for idx, end in enumerate(options):
                    trial, area = cap(end, samples)
                    disc_tests[name, role, idx] = area, conflicts(trial, sources, fj)
        require(len(disc_tests) == 120, "incomplete menu")
        failures = [dict(segment=s, role=r, option=i, area_mm2=a, conflicts=h)
                    for (s, r, i), (a, h) in disc_tests.items() if h]
        require([(r["segment"], r["role"], r["option"]) for r in failures] == [("RRV", "IN", 1)],
                "additional cap conflict requires a separate review")
        pairs = missed = rejected = extra = 0
        peak = 0.
        seen = set()
        for row in original_results["rows"]:
            name = row["segment"]
            blocked = False
            for k, r in enumerate(("IN", "OUT")):
                i = row[("inlet", "outlet")[k]]
                a, h = disc_tests[name, r, i]
                peak = max(peak, abs(a - row["cap_mm2"][k]))
                blocked |= bool(h)
            pair = name, row["inlet"], row["outlet"]
            require(pair not in seen, "repeated trial")
            seen.add(pair)
            pairs += 1
            rejected += int(blocked)
            missed += int(not blocked and not row["separated"])
            extra += int(blocked and row["separated"])
        require(pairs == 900 and peak < 1e-9, "cap replay disagreement")
        study.append(dict(samples=samples, caps=len(disc_tests), references=len(sources),
                          failures=failures, checked_pairs=pairs, rejected=rejected, missed=missed,
                          extra=extra, max_cap_area_difference_mm2=peak, source_sha256=sha(results / (key+".json"))))
        print(key, rejected, "excluded pairs", missed, "missed", extra, "extra", flush=True)
    overlap = measure(region, tasks["RRV"][1][0][1], raw)
    record(out, dict(schema="healthhub.plane-conflict.v1", ports_sha256=LOCK,
                     scale=SCALE, segment="RRV", option=1, neighbor="FJ3578",
                     cap_checks=study, overlay=overlap))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--raw", type=Path, default=ROOT / "data/raw")
    parser.add_argument("--results", type=Path, default=ROOT / "reports/codex/lumen/pairs")
    parser.add_argument("--out", type=Path, required=True)
    options = parser.parse_args()
    run(options.input, options.raw, options.results, options.out)
