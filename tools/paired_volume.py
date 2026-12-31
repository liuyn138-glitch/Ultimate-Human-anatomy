"""Verify ordered cuts with VTK area integrals, independent of retained tetrahedral fractions."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import sys
from zipfile import ZipFile

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from hh.atlas import ARCHIVE, sha
from tools.reopen_ports import original, recut, vtkVersion
from tools.paired_ends import LOCK
from research.renal_lumen.ports import read, record
from research.renal_lumen.pairing import MENU
from research.renal_lumen.surfaces import require


def velocity_integral(ring, origin, n, norm, distance_difference, area):
    """Oriented triangular fan integral of an affine function over a VTK boundary."""
    r = ring - origin
    da = .5 * (np.cross(r, np.roll(r, -1, axis=0)) @ n)
    require(abs(abs(da.sum()) - area) < 1e-9, "incorrect fan area")
    d = distance_difference(ring)
    require(d.min() > 0, "nonpositive sweep")
    means = (distance_difference(origin) + d + np.roll(d, -1)) / 3.
    return float(abs(da @ means) / norm)


def volume(poly, points, a, b, q):
    """Linearly blended signed distances, origin on the line joining plane anchors."""
    p, n = a
    r, m = b
    length0 = float((r - p) @ n)
    length1 = float((r - p) @ m)
    require(min(length0, length1) > 0 and n @ m > 0, "reversed plane family")

    def difference(x):
        return (x - p) @ n - (x - r) @ m

    x = (points - p) @ n
    y = (points - r) @ m
    internal = (x > 0.) & (y < 0.)
    knots = np.unique(np.r_[0., x[internal] / (x[internal] - y[internal]), 1.])
    nodes, weights = np.polynomial.legendre.leggauss(q)
    total, calls = 0., 0
    for left, right in zip(knots[:-1], knots[1:], strict=True):
        h = (right - left) / 2.
        for t, w in zip((left + right) / 2. + h * nodes, h * weights, strict=True):
            normal = n * (1 - t) + m * t
            norm = float(np.linalg.norm(normal))
            normal /= norm
            lam = t * length1 / ((1 - t) * length0 + t * length1)
            center = p + lam * (r - p)
            ring, area = recut(poly, center, normal)
            total += float(w * velocity_integral(ring, center, normal, norm, difference, area))
            calls += 1
    return total, calls


def one(spec):
    folder, raw, s = spec
    with ZipFile(raw / ARCHIVE) as archive:
        points, _, poly = original(archive, s["fj"])
    choices = read(folder / "plane-tests.json")
    planes = []
    for p in s["ports"]:
        values = [v for v in choices if v["port_id"] == p["port_id"]]
        require([(v["mode"], v["value"]) for v in values] == list(MENU[1:]), "wrong menu")
        ends = [(p["source"]["plane_origin_mm"], s["axis"])]
        ends.extend((v["origin_mm"], v["axis"]) for v in values)
        planes.append([(np.array(u), np.array(n) / np.linalg.norm(n)) for u, n in ends])
    rows = []
    for i, a in enumerate(planes[0]):
        for j, b in enumerate(planes[1]):
            low, count = volume(poly, points, a, b, 4)
            high, calls = volume(poly, points, a, b, 8)
            require(high > 0 and abs(low / high - 1) < 1e-6, "quadrature check")
            rows.append(dict(segment=s["id"], inlet=i, outlet=j,
                             q4_mm3=low, q8_mm3=high, sections=calls + count))
    print(s["id"], len(rows), sum(r["sections"] for r in rows), "sections", flush=True)
    return rows


def run(folder, raw, out, workers):
    sp = read(folder / "ports.json")
    require(1 <= workers <= 4 and not out.exists(), "choose a fresh output and 1 to 4 workers")
    require(sha(folder / "ports.json") == LOCK and sha(raw / ARCHIVE) == sp["source"]["sha256"]
            and sha(folder / "plane-tests.json") == sp["experiments_sha256"]["plane-tests.json"],
            "requires locked alpha.1 inputs")
    with ProcessPoolExecutor(max_workers=workers) as pool:
        result = pool.map(one, [(folder, raw, s) for s in sp["segments"]])
        rows = [r for group in result for r in group]
    require(len(rows) == 900, "incomplete cuts")
    record(out, dict(vtk=vtkVersion.GetVTKVersion(), ports_sha256=LOCK, rows=rows))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--raw", type=Path, default=ROOT / "data/raw")
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    run(args.input, args.raw, args.out, args.workers)
