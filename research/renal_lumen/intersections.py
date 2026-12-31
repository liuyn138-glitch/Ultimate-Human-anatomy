"""Self intersection screen on the exact binary coordinates of small derived triangle meshes."""
from collections import Counter
import numpy as np
from tools.self_overlap import candidates, normal, intersect, extra_touch, cross, dist
from .surfaces import require


def screen(points, faces):
    require(np.isfinite(points).all() and len(points)<=200_000 and len(faces)<=400_000, "screen bounds")
    # Binary floating point is dyadic. Converting to one exact common scale
    # avoids a tolerance for deciding which side of a plane a vertex is on.
    raw = [[float(x).as_integer_ratio() for x in row] for row in points]
    scale = max(den for row in raw for _,den in row)
    pos = [tuple(n*(scale//den) for n,den in row) for row in raw]
    require(len(set(pos))==len(pos),"duplicate coordinates")
    t = [tuple(pos[i] for i in f) for f in faces]
    norms = [normal(r) for r in t]
    require(all(any(n) for n in norms), "degenerate triangle")
    counts = Counter()
    for ii,jj in candidates(points,faces):
        shared = (faces[ii,:,None]==faces[jj,None,:]).sum(axis=(1,2))
        for i,j,n in zip(ii.tolist(),jj.tolist(),shared.tolist()):
            require(n<3,"duplicate cell")
            if n==2 and any(cross(norms[i],norms[j])):
                continue
            if n==1:
                other = [q for q in t[j] if q not in t[i]]
                s = [dist(norms[i],t[i][0],q) for q in other]
                if s[0]*s[1] > 0:
                    continue
            kind = intersect(t[i],t[j],norms[i],norms[j])
            if not kind:
                continue
            if n and kind in ("contact","edge_contact") and (n==2 or
                    (kind=="contact" and not extra_touch(t[i],t[j]))):
                continue
            counts[kind] += 1
    return dict(sorted(counts.items()))
