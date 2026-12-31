"""Exact triangle intersection predicates for the archived decimal OBJ positions.

One FJ at a time. Broad phase uses closed AABBs. Shared positions count as
incident even along OBJ texture seams. No mesh is modified or exported.
"""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import csv
from decimal import Decimal
from fractions import Fraction
import json
from pathlib import Path
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from hh.atlas import ARCHIVE, EXPECTED, ROI, members, read_obj, sha


def sub(a, b):
    return a[0]-b[0], a[1]-b[1], a[2]-b[2]


def cross(a, b):
    return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])


def normal(t):
    return cross(sub(t[1], t[0]), sub(t[2], t[0]))


def dist(n, p, x):
    return n[0]*(x[0]-p[0])+n[1]*(x[1]-p[1])+n[2]*(x[2]-p[2])


def planar(a, b, n):
    # Project away a nonzero normal coordinate. Test normals of all six 2D edges.
    k = next(i for i in range(3) if n[i])
    i, j = (k+1) % 3, (k+2) % 3
    touching = False
    for t in (a, b):
        for pos, p in enumerate(t):
            q = t[pos-1]
            x, y = q[i]-p[i], p[j]-q[j]
            left = [r[i]*y+r[j]*x for r in a]
            right = [r[i]*y+r[j]*x for r in b]
            width = min(max(left), max(right)) - max(min(left), min(right))
            if width < 0:
                return None
            touching |= width == 0
    return "contact" if touching else "coplanar"


def interval(t, distances, axis):
    hits = [p[axis] for p, d in zip(t, distances) if not d]
    for i, d in enumerate(distances):
        e = distances[i-1]
        if d*e < 0:
            hits.append(Fraction(d*t[i-1][axis]-e*t[i][axis], d-e))
    return min(hits), max(hits)


def intersect(a, b, na=None, nb=None):
    """Classify intersections of two non-degenerate triangles on an integer lattice."""
    na, nb = na or normal(a), nb or normal(b)
    if not any(na) or not any(nb):
        raise ValueError("degenerate triangle")
    db = [dist(na, a[0], x) for x in b]
    if min(db) > 0 or max(db) < 0:
        return None
    if not any(db):
        return planar(a, b, na)
    da = [dist(nb, b[0], x) for x in a]
    if min(da) > 0 or max(da) < 0:
        return None
    axis = next(i for i, v in enumerate(cross(na, nb)) if v)
    l1, r1 = interval(a, da, axis)
    l2, r2 = interval(b, db, axis)
    start, stop = max(l1, l2), min(r1, r2)
    if start > stop:
        return None
    if start == stop:
        return "contact"
    if not (min(da) < 0 < max(da) and min(db) < 0 < max(db)):
        return "edge_contact"
    return "crossing"


def extra_touch(a, b):
    """Check a contact along shared-endpoint collinear edges, beyond that endpoint."""
    origin, = set(a) & set(b)
    for p in a:
        if p == origin:
            continue
        u = sub(p, origin)
        for q in b:
            if q == origin:
                continue
            v = sub(q, origin)
            if not any(cross(u, v)) and sum(x*y for x,y in zip(u, v)) > 0:
                return True
    return False


def separating_axis_check(a, b):
    """Independent, inclusive triangle test. Also handles coplanar triangles."""
    ea = [sub(p, a[i-1]) for i,p in enumerate(a)]
    eb = [sub(p, b[i-1]) for i,p in enumerate(b)]
    na, nb = cross(ea[0], ea[1]), cross(eb[0], eb[1])
    axes = [na, nb] + [cross(u,v) for u in ea for v in eb]
    if not any(cross(na, nb)):
        axes.extend(cross(na, e) for e in ea+eb)
    for x, y, z in axes:
        left = [x*i+y*j+z*k for i,j,k in a]
        right = [x*i+y*j+z*k for i,j,k in b]
        if min(left) > max(right) or min(right) > max(left):
            return False
    return True


def candidates(x, faces, limit=65536):
    """Vectorised BVH traversal. Morton order affects speed only, never culling."""
    import numpy as np
    t = x[faces]
    lo, hi = t.min(axis=1), t.max(axis=1)
    c = (lo+hi)/2
    q = ((c-c.min(axis=0))/np.maximum(np.ptp(c, axis=0), 1e-50) * 1048575).astype(np.uint64)
    key = np.zeros(len(faces), np.uint64)
    for bit in range(20):
        for axis in range(3):
            key |= ((q[:,axis] >> bit) & 1) << (3*bit+axis)
    perm = np.argsort(key, kind="stable")
    levels = [(lo[perm], hi[perm])]
    while len(levels[-1][0]) > 1:
        a, b = levels[-1]
        idx = np.arange(0, len(a), 2)
        levels.append((np.minimum.reduceat(a, idx, axis=0), np.maximum.reduceat(b, idx, axis=0)))

    def visit(i, j, level):
        a, b = levels[level]
        if not level:
            sel = i < j
            if sel.any():
                yield perm[i[sel]], perm[j[sel]]
            return
        a, b = levels[level-1]
        for off in range(0, len(i), limit):
            ii = i[off:off+limit]*2
            jj = j[off:off+limit]*2
            u, v = np.concatenate((ii, ii, ii+1, ii+1)), np.concatenate((jj, jj+1, jj, jj+1))
            valid = (u <= v) & (v < len(a))
            u, v = u[valid], v[valid]
            hit = np.all(a[u] <= b[v], axis=1) & np.all(b[u] >= a[v], axis=1)
            if hit.any():
                yield from visit(u[hit], v[hit], level-1)
    yield from visit(np.array([0]), np.array([0]), len(levels)-1)


def lattice(lines, xyz):
    # The scale is derived from the original decimal strings, not rounded floats.
    raw = [tuple(Decimal(x.decode("ascii")) for x in line.split()[1:4])
           for line in lines if line.split(maxsplit=1)[:1] == [b"v"]]
    places = max(0, -min(x.as_tuple().exponent for p in raw for x in p))
    if len(raw) != len(xyz) or places > 16 or any(abs(x) >= 10**8 for p in raw for x in p):
        raise ValueError("unexpected OBJ decimal range")
    factor = 10**places
    return [tuple(int(v*factor) for v in p) for p in raw]


def audit_one(args):
    import numpy as np
    path, fj, member = args
    with zipfile.ZipFile(path) as z:
        lines = z.read(member).splitlines()
    xyz, faces = read_obj(lines)
    if any(len(t) != 3 for t in faces):
        raise ValueError("non-triangle in "+fj)
    pts = lattice(lines, xyz)
    ids = {}
    seams = np.asarray([ids.setdefault(p, len(ids)) for p in pts])
    f = np.asarray(faces)
    merged = seams[f]
    tris = [tuple(pts[k] for k in face) for face in faces]
    normals = [normal(t) for t in tris]
    active = np.asarray([any(n) for n in normals])
    counts, witnesses = Counter(), {}
    for ii, jj in candidates(np.asarray(xyz), f):
        keep = active[ii] & active[jj]
        shared = np.zeros(len(ii), dtype=np.int8)
        for axis in range(3):
            shared += (merged[ii,axis,None] == merged[jj]).any(axis=1)
        counts["duplicates"] += int((keep & (shared == 3)).sum())
        keep &= shared < 3
        counts["incident_tested"] += int((keep & (shared > 0)).sum())
        for i, j, incident in zip(ii[keep].tolist(), jj[keep].tolist(), shared[keep].tolist()):
            if not incident:
                counts["tested"] += 1
            elif incident == 2 and any(cross(normals[i], normals[j])):
                # Two distinct planes meet only on their shared line.
                continue
            elif incident == 1:
                other = [p for p in tris[j] if p not in tris[i]]
                if dist(normals[i], tris[i][0], other[0])*dist(normals[i], tris[i][0], other[1]) > 0:
                    continue
            kind = intersect(tris[i], tris[j], normals[i], normals[j])
            # Check every disjoint-vertex hit, every renal candidate and a fixed
            # subsample of the remaining negatives with a separate SAT test.
            if not incident and (kind or fj in ROI or (i*31+j) % 997 == 0):
                counts["sat_checked"] += 1
                if separating_axis_check(tris[i], tris[j]) != bool(kind):
                    raise ValueError("independent predicate disagreement in "+fj)
            if not kind:
                continue
            if incident and kind in ("contact", "edge_contact"):
                if incident == 2 or (kind == "contact" and not extra_touch(tris[i], tris[j])):
                    continue
            if kind == "edge_contact":
                kind = "contact"
            label = ("incident_" if incident else "") + kind
            counts[label] += 1
            witnesses.setdefault(label, tuple(sorted((i+1, j+1))))
    return dict(fj=fj, role=ROI[fj][1] if fj in ROI else "", faces=len(f), degenerate=int((~active).sum()),
                **{k: counts[k] for k in ("tested", "crossing", "coplanar", "contact", "duplicates")},
                **{k: counts[k] for k in ("incident_tested", "incident_crossing", "incident_coplanar",
                                         "incident_contact", "sat_checked")},
                first_pairs=" ".join(f"{k}={i}/{j}" for k,(i,j) in sorted(witnesses.items())))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--raw", type=Path, default=ROOT/"data/raw")
    p.add_argument("--scope", choices=("body","renal"), default="body")
    p.add_argument("--workers", type=int, choices=range(1,9), default=3)
    p.add_argument("--out", type=Path, required=True)
    opt = p.parse_args()
    path = opt.raw/ARCHIVE
    lock = json.loads((ROOT/"reports/codex/sources.lock.json").read_bytes())
    if opt.out.exists() or sha(path) != lock[ARCHIVE]["sha256"]:
        raise ValueError("require new output and reviewed archive")
    with zipfile.ZipFile(path) as z:
        paths = members(z)
    if len(paths) != EXPECTED or not ROI.keys() <= paths.keys():
        raise ValueError("unexpected inventory")
    tasks = [(path, fj, name) for fj,name in sorted(paths.items()) if opt.scope == "body" or fj in ROI]
    rows = []
    with ProcessPoolExecutor(opt.workers) as pool:
        for row in pool.map(audit_one, tasks, chunksize=2):
            rows.append(row)
            if len(rows) % 100 == 0:
                print("processed", len(rows), flush=True)
    with opt.out.open("x", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print(len(rows), {k: sum(r[k] or 0 for r in rows) for k in list(rows[0])[2:-1]})


if __name__ == "__main__":
    main()
