"""Second contact check on a reviewed batch. Reuses the loft but not its collision code."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "validation"))
from self_intersection import normal, triangles_meet
from hh.atlas import sha
from research.renal_lumen.pairing import MENU, tube
from research.renal_lumen.ports import read, record
from research.renal_lumen.surfaces import require
from research.renal_lumen.trunks import TARGETS
from tools.paired_ends import prepare, LOCK


def integer(v):
    """Common, exact dyadic scale for the locked atlas range. Never round to a grid."""
    num, den = float(v).as_integer_ratio()
    require(den <= 2**100, "outside dyadic range")
    return num * (2**100 // den)


class Surface:
    def __init__(self, xyz, faces):
        self.xyz = xyz
        tri = xyz[faces]
        self.low, self.high = tri.min(1), tri.max(1)
        self.lo, self.hi = xyz.min(0), xyz.max(0)
        self.p = [tuple(map(integer, pt)) for pt in xyz.tolist()]
        self.t = [(self.p[a], self.p[b], self.p[c]) for a, b, c in faces.tolist()]
        self.n = [normal(t) for t in self.t]
        require(all(any(n) for n in self.n), "degenerate triangle")


def blocks(a, b):
    """Direct Cartesian products in bounded blocks, using inclusive box comparisons."""
    ai = np.flatnonzero(((a.low <= b.hi) & (a.high >= b.lo)).all(1))
    bi = np.flatnonzero(((b.low <= a.hi) & (b.high >= a.lo)).all(1))
    if not len(ai) or not len(bi):
        return
    step = max(1, 250000 // len(bi))
    lo, hi = b.low[bi].T, b.high[bi].T
    for start in range(0, len(ai), step):
        ids = ai[start:start + step]
        lower, upper = a.low[ids].T, a.high[ids].T
        mask = np.ones((len(ids), len(bi)), bool)
        for k in range(3):
            mask &= lower[k, :, None] <= hi[k]
            mask &= upper[k, :, None] >= lo[k]
        i, j = np.nonzero(mask)
        yield ids[i].tolist(), bi[j].tolist()


def ray(a, b, probe, axis):
    """Parity of positive-axis intersections. Ambiguous rays return None."""
    x = a.xyz[probe]
    p = a.p[probe]
    u, v = (axis + 1) % 3, (axis + 2) % 3
    candidates = np.flatnonzero((b.high[:, axis] >= x[axis]) &
                                (b.low[:, u] <= x[u]) & (x[u] <= b.high[:, u]) &
                                (b.low[:, v] <= x[v]) & (x[v] <= b.high[:, v]))

    def turn(y, z):
        return (y[u] - p[u]) * (z[v] - p[v]) - (y[v] - p[v]) * (z[u] - p[u])

    count = 0
    for i in candidates.tolist():
        r, s, t = b.t[i]
        weights = turn(s, t), turn(t, r), turn(r, s)
        low, high = min(weights), max(weights)
        if low < 0 < high:
            continue
        if low == 0 or high == 0:
            return None
        numerator = sum(w * (y[axis] - p[axis]) for w, y in zip(weights, (r, s, t), strict=True))
        require(numerator != 0, "contact missed by first pass")
        if numerator * sum(weights) > 0:
            count += 1
    return bool(count % 2)


def enclosed(a, b):
    # Use only after ruling out any intersection of connected closed boundaries.
    if (a.lo < b.lo).any() or (a.hi > b.hi).any():
        return False
    for k in range(len(a.p)):
        for axis in range(3):
            flag = ray(a, b, k, axis)
            if flag is not None:
                return flag
    raise ValueError("no unambiguous ray")


def classify(a, b):
    if (a.lo > b.hi).any() or (b.lo > a.hi).any():
        return "separate", 0, 0
    candidates = hits = 0
    for left, right in blocks(a, b):
        candidates += len(left)
        for i, j in zip(left, right, strict=True):
            hits += triangles_meet(a.t[i], b.t[j], a.n[i], b.n[j])
    if hits:
        return "intersect", hits, candidates
    if enclosed(a, b):
        return "first_inside_second", 0, candidates
    if enclosed(b, a):
        return "second_inside_first", 0, candidates
    return "separate", 0, candidates


def begin(folder, raw):
    global REGION, TASKS, SURFACES
    REGION, TASKS = prepare(folder, raw)
    SURFACES = {k: Surface(s.xyz, s.faces) for k, s in REGION.items()}


def one(row):
    name, i, j = row["segment"], row["inlet"], row["outlet"]
    fj = TARGETS[name]
    _, (starts, finishes), _ = TASKS[name]
    pair, meta = tube(REGION[fj], starts[i], finishes[j], baseline=i == j == 0)
    require(not row["self_hits"] and abs(meta["volume_mm3"] - row["volume_mm3"]) < 1e-9,
            "expected checked mesh")
    a = Surface(*pair)
    n = hits = 0
    for other, b in SURFACES.items():
        state, count, both = classify(a, b)
        default = "first_inside_second" if fj == other else "separate"
        expected = row["conflicts"].get(other, {})
        require(state == expected.get("state", default)
                and count == sum(expected.get("hits", {}).values()),
                f"mismatch for {name} {i} {j} vs {other}")
        hits += count
        n += both
    return dict(segment=name, inlet=i, outlet=j, tested=len(SURFACES), hits=hits, pairs=n)


def verify(args):
    data = read(args.study)
    labels = [(s, i, j) for s in TARGETS for i in range(15) for j in range(15)]
    require(1 <= args.workers <= 4 and not args.out.exists() and
            data["ports_sha256"] == LOCK and data["menu"] == list(map(list, MENU)) and
            data["stations"] == 25 and data["samples"] == 96 and
            [(r["segment"], r["inlet"], r["outlet"]) for r in data["rows"]] == labels,
            "requires all full-resolution alpha.1 trials")
    with ProcessPoolExecutor(max_workers=args.workers, initializer=begin,
                             initargs=(args.input, args.raw)) as pool:
        result = []
        for r in pool.map(one, data["rows"]):
            result.append(r)
            if len(result) % 75 == 0:
                print(len(result), "checked", flush=True)
    record(args.out, dict(study_sha256=sha(args.study), rows=result,
                          predicate_sha256=sha(ROOT / "validation/self_intersection.py")))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--raw", type=Path, default=ROOT / "data/raw")
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--study", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    verify(parser.parse_args())
