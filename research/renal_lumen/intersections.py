"""Self intersection screen on the exact binary coordinates of small derived triangle meshes."""
from collections import Counter
import numpy as np
from tools.self_overlap import candidates, normal, intersect, extra_touch, cross, dist
from .surfaces import require


def check_indices(points, faces):
    require(points.ndim==2 and points.shape[1]==3 and points.dtype.kind=="f" and
            points.itemsize<=8 and np.isfinite(points).all() and 3<=len(points)<=200_000 and
            faces.ndim==2 and faces.shape[1]==3 and faces.dtype.kind in "iu" and
            1<=len(faces)<=400_000 and faces.min()>=0 and faces.max()<len(points), "screen bounds")


def screen(points, faces):
    check_indices(points,faces)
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


def winding(mesh,point):
    """Oriented solid angle at one point, used only after a disjoint-surface test."""
    points,faces=mesh
    p=points-point
    lengths=np.linalg.norm(p,axis=1)
    require(np.min(lengths)>0,"point on a vertex")
    a,b,c=(p/lengths[:,None])[faces].transpose(1,0,2)
    num=np.sum(a*np.cross(b,c),axis=1)
    den=1+np.sum(a*b+b*c+c*a,axis=1)
    turns=float(np.sum(np.arctan2(num,den))/(2*np.pi))
    require(min(abs(turns),abs(turns-1))<1e-7,"ambiguous winding or invalid orientation")
    return bool(turns>.5)


def relation(first,second):
    """Intersection or strict containment of two connected, closed, outward, simple surfaces.

    Keep original components separate. This routine classifies stored binary
    coordinates only. It is not a tolerance or minimum-clearance certificate.
    """
    a,b=first
    c,d=second
    check_indices(a,b)
    check_indices(c,d)
    if (a.min(0)>c.max(0)).any() or (c.min(0)>a.max(0)).any():
        return dict(state="separate",hits={})
    t1,t2=a[b],c[d]
    lo,hi=np.maximum(a.min(0),c.min(0)),np.minimum(a.max(0),c.max(0))
    subsets=[t[(t.min(1)<=hi).all(1)&(t.max(1)>=lo).all(1)] for t in (t1,t2)]
    counts=Counter()
    if all(len(t) for t in subsets):
        # Binary64 numbers have a common exact denominator, shared by both inputs.
        packed=np.concatenate(subsets)
        count=len(subsets[0])
        from tools.cross_surfaces import candidates as across
        tag=np.arange(len(packed))>=count
        # Use signed ids since the BVH reserves -1 for mixed labels.
        cache={}
        def scaled(x):
            n,d=float(x).as_integer_ratio()
            return n*(den//d)
        def dyadic(i):
            if i not in cache:
                cache[i]=tuple(tuple(scaled(v) for v in p) for p in packed[i])
            return cache[i]
        den=max(float(x).as_integer_ratio()[1] for x in packed.flat)
        for left,right in across(packed,tag.astype(np.int32)):
            for i,j in zip(left.tolist(),right.tolist(),strict=True):
                require(i<count<=j,"unexpected mixed pair")
                kind=intersect(dyadic(i),dyadic(j))
                if kind:
                    counts[kind]+=1
    if counts:
        return dict(state="intersect",hits=dict(sorted(counts.items())))
    if winding(second,a[0]):
        return dict(state="first_inside_second",hits={})
    if winding(first,c[0]):
        return dict(state="second_inside_first",hits={})
    return dict(state="separate",hits={})
