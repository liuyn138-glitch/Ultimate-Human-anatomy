"""Independent exact count of self-intersections inside each source mesh.

    python validation/self_intersection.py --archive isa_BP3D_4.0_obj_99.zip \
        [--compare reports/codex/acceptance/self-overlap.csv] [--scope renal] --out FILE.csv

Counts pairs of non-degenerate triangles that share no vertex position and still
meet, touching included. Two triangles meet if and only if an edge of one meets the
other, which is decided with integer determinants of the decimal coordinates. The
broad phase is a sweep along x. Neither step is shared with tools/self_overlap.py.
Pairs that share a position (neighbours) are not examined. Needs NumPy.
"""

from __future__ import annotations

import argparse
import csv
import os
import sys
import zipfile
from concurrent.futures import ProcessPoolExecutor
from fractions import Fraction
from pathlib import Path, PurePosixPath
from typing import Sequence

from atlas_check import ROLE_OF

Point = tuple[int, int, int]
Triangle = tuple[Point, Point, Point]


def sign(value: int) -> int:
    return (value > 0) - (value < 0)


def volume(a: Sequence[int], b: Sequence[int], c: Sequence[int], d: Sequence[int]) -> int:
    """Six times the signed volume of the tetrahedron abcd."""
    ax, ay, az = a[0] - d[0], a[1] - d[1], a[2] - d[2]
    bx, by, bz = b[0] - d[0], b[1] - d[1], b[2] - d[2]
    cx, cy, cz = c[0] - d[0], c[1] - d[1], c[2] - d[2]
    return ax * (by * cz - bz * cy) - ay * (bx * cz - bz * cx) + az * (bx * cy - by * cx)


def normal(t: Triangle) -> Point:
    u, v = [b - a for a, b in zip(t[0], t[1])], [b - a for a, b in zip(t[0], t[2])]
    return (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])


def _turn(a: Sequence[int], b: Sequence[int], c: Sequence[int]) -> int:
    return sign((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]))


def _within(a: Sequence[int], b: Sequence[int], p: Sequence[int]) -> bool:
    return min(a[0], b[0]) <= p[0] <= max(a[0], b[0]) and min(a[1], b[1]) <= p[1] <= max(a[1], b[1])


def _segments_meet(a, b, c, d) -> bool:
    p, q, r, s = _turn(a, b, c), _turn(a, b, d), _turn(c, d, a), _turn(c, d, b)
    if p * q < 0 and r * s < 0:
        return True
    return (p == 0 and _within(a, b, c)) or (q == 0 and _within(a, b, d)) or (r == 0 and _within(c, d, a)) or (s == 0 and _within(c, d, b))


def _inside(p, t) -> bool:
    turns = {_turn(t[i], t[(i + 1) % 3], p) for i in range(3)}
    return not {1, -1} <= turns


def _edge_meets(p: Point, q: Point, t: Triangle, n: Point, dp: int, dq: int) -> bool:
    """Closed segment pq against closed triangle t; dp and dq are the plane sides."""
    if dp * dq > 0:
        return False
    if dp == 0 and dq == 0:  # coplanar: drop the largest normal component
        axis = max(range(3), key=lambda i: abs(n[i]))
        flat = lambda v: tuple(v[i] for i in range(3) if i != axis)
        corners, a, b = [flat(v) for v in t], flat(p), flat(q)
        return _inside(a, corners) or _inside(b, corners) or any(_segments_meet(a, b, corners[i], corners[(i + 1) % 3]) for i in range(3))
    turns = {sign(volume(p, q, t[i], t[(i + 1) % 3])) for i in range(3)}
    return not {1, -1} <= turns


def triangles_meet(a: Triangle, b: Triangle, na: Point | None = None, nb: Point | None = None) -> bool:
    na, nb = na or normal(a), nb or normal(b)
    da = [volume(*a, p) for p in b]
    if min(da) > 0 or max(da) < 0:
        return False
    db = [volume(*b, p) for p in a]
    if min(db) > 0 or max(db) < 0:
        return False
    return (any(_edge_meets(b[i], b[(i + 1) % 3], a, na, da[i], da[(i + 1) % 3]) for i in range(3))
            or any(_edge_meets(a[i], a[(i + 1) % 3], b, nb, db[i], db[(i + 1) % 3]) for i in range(3)))


def count(text: str) -> tuple[int, int, int, int]:
    """(faces, degenerate faces, candidate pairs, meeting pairs) of one triangulated OBJ."""
    import numpy as np
    raw, faces = [], []
    for line in text.splitlines():
        if line.startswith("v "):
            raw.append([Fraction(c) for c in line.split()[1:4]])
        elif line.startswith("f "):
            faces.append([int(token.split("/")[0]) - 1 for token in line.split()[1:]])
    if any(len(f) != 3 for f in faces):
        raise ValueError("only triangle meshes are supported")
    scale = 1
    while any((c * scale).denominator != 1 for p in raw for c in p):
        scale *= 10
    points = [tuple(int(c * scale) for c in p) for p in raw]
    index: dict[Point, int] = {}
    merged = [index.setdefault(p, len(index)) for p in points]
    triangles = [tuple(points[i] for i in f) for f in faces]
    corners = [frozenset(merged[i] for i in f) for f in faces]
    normals = [normal(t) for t in triangles]
    boxes = [[(min(c), max(c)) for c in zip(*t)] for t in triangles]
    # Rounding to float64 is monotone, so this finds a superset; exact boxes decide.
    lows = np.array([[float(c[0]) for c in b] for b in boxes])
    highs = np.array([[float(c[1]) for c in b] for b in boxes])
    order = np.argsort(lows[:, 0], kind="stable")
    low, high = lows[order], highs[order]
    ends = np.searchsorted(low[:, 0], high[:, 0], side="right")
    candidates = meeting = 0
    for a in range(len(order)):
        i = int(order[a])
        if ends[a] <= a + 1 or not any(normals[i]):
            continue
        near = slice(a + 1, int(ends[a]))
        hit = ((low[near, 1] <= high[a, 1]) & (high[near, 1] >= low[a, 1]) & (low[near, 2] <= high[a, 2]) & (high[near, 2] >= low[a, 2]))
        for j in order[near][hit].tolist():
            if not any(normals[j]) or corners[i] & corners[j]:
                continue
            if any(p[1] < q[0] or q[1] < p[0] for p, q in zip(boxes[i], boxes[j])):
                continue
            candidates += 1
            meeting += triangles_meet(triangles[i], triangles[j], normals[i], normals[j])
    return len(faces), sum(not any(n) for n in normals), candidates, meeting


def _one(job: tuple[str, str, str]) -> tuple[str, int, int, int, int]:
    archive, fj, member = job
    with zipfile.ZipFile(archive) as z:
        return (fj, *count(z.read(member).decode("utf-8")))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Exact self-intersection count of the source meshes.")
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--compare", type=Path, help="table written by tools/self_overlap.py")
    parser.add_argument("--scope", choices=("renal", "body"), default="body")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.out.exists():
        print(f"ERROR: {args.out} exists", file=sys.stderr)
        return 2
    with zipfile.ZipFile(args.archive) as z:
        jobs = [(str(args.archive), PurePosixPath(i.filename).stem, i.filename, i.file_size) for i in z.infolist() if i.filename.endswith(".obj")]
    jobs = sorted((j for j in jobs if args.scope == "body" or j[1] in ROLE_OF), key=lambda j: -j[3])
    with ProcessPoolExecutor(os.cpu_count()) as pool:
        rows = sorted(pool.map(_one, [j[:3] for j in jobs]))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with open(args.out, "w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(["fj", "faces", "degenerate", "candidate_pairs", "meeting_pairs"])
        writer.writerows(rows)
    print(f"{len(rows)} meshes, {sum(r[3] for r in rows)} candidate pairs, {sum(r[4] for r in rows)} meeting, "
          f"in {sum(r[4] > 0 for r in rows)} meshes; renal {sum(r[4] for r in rows if r[0] in ROLE_OF)}")
    if args.compare:
        with open(args.compare, encoding="utf-8-sig", newline="") as handle:
            other = {r["fj"]: (int(r["faces"]), int(r["degenerate"]), int(r["tested"]), int(r["crossing"]) + int(r["coplanar"]) + int(r["contact"]))
                     for r in csv.DictReader(handle)}
        different = [r[0] for r in rows if other.get(r[0]) != r[1:]]
        print(f"compared with {args.compare.name}: {len(different)} meshes differ {different[:10]}")
        return 1 if different else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
