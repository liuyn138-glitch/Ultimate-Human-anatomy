"""Topology and oriented geometry for a triangulated surface with exact shared indices."""
from dataclasses import dataclass
from itertools import chain

import numpy as np


def require(condition, message):
    if not condition:
        raise ValueError(message)


def unit(v):
    r = float(np.linalg.norm(v))
    require(r > 0 and np.isfinite(r), "invalid direction")
    return v / r


def cycles(edges):
    """Each boundary vertex has exactly one incoming and one outgoing edge."""
    successor = {}
    targets = set()
    for a, b in edges:
        require(a != b and a not in successor and b not in targets, "pinched or branching boundary")
        successor[a] = b
        targets.add(b)
    require(targets == set(successor), "open chain")
    out = []
    while successor:
        a = min(successor)
        ring = [a]
        b = successor.pop(a)
        while b != a:
            ring.append(b)
            b = successor.pop(b)
        require(len(ring) >= 3, "short loop")
        out.append(ring)
    return out


@dataclass
class Topology:
    euler: int
    edges: int
    boundary: list


def topology(triangles, nodes):
    """Detect edge defects, inconsistent orientation, disconnected and pinched fans."""
    f = np.asarray(triangles)
    require(f.ndim==2 and f.shape[1]==3 and len(f)>0 and f.dtype.kind in "iu" and
            0 <= f.min() < f.max() < nodes and len(np.unique(f))==nodes, "indices or isolated node")
    require(np.all(np.diff(np.sort(f,axis=1),axis=1)>0), "degenerate indices")
    # Halfedges 3*t + i: corner i to corner i+1.
    src = f.reshape(-1)
    dst = np.roll(f, -1, axis=1).reshape(-1)
    keys = np.minimum(src,dst).astype(np.int64)*nodes+np.maximum(src,dst)
    order = np.argsort(keys,kind="stable")
    ordered = keys[order]
    start = np.flatnonzero(np.r_[True,ordered[1:]!=ordered[:-1]])
    count = np.diff(np.r_[start,len(order)])
    require(count.max() <= 2, "nonmanifold edge")
    single = order[start[count==1]]
    paired = start[count==2]
    a, b = order[paired], order[paired+1]
    require(np.all(src[a]==dst[b]) and np.all(dst[a]==src[b]), "inconsistent edge orientation")
    boundary = cycles(zip(src[single].tolist(),dst[single].tolist()))
    twin = np.full(len(src), -1, np.int64)
    twin[a], twin[b] = b, a
    # The link of each vertex is a single cycle (interior) or path (boundary).
    around = np.where(twin<0,-1,twin-twin%3+(twin+1)%3).tolist()
    visited = bytearray(len(src))
    vertex_seen = bytearray(nodes)
    source = src.tolist()
    starts = (single-single%3+(single+1)%3).tolist()
    for first in chain(starts, range(len(src))):
        if visited[first]:
            continue
        v = source[first]
        require(not vertex_seen[v], "disconnected vertex fan")
        vertex_seen[v] = 1
        k = first
        while k != -1 and not visited[k]:
            visited[k] = 1
            k = around[k]
        require(k == -1 or k == first, "broken vertex fan")
    # A connected set of faces is required even if Euler counts happen to match.
    neighbor = (twin.reshape(-1,3)//3).tolist()
    todo, reached = [0], bytearray(len(f))
    reached[0] = 1
    while todo:
        for j in neighbor[todo.pop()]:
            if j >= 0 and not reached[j]:
                reached[j] = 1
                todo.append(j)
    require(all(reached), "disconnected mesh")
    return Topology(int(nodes-len(start)+len(f)),len(start),boundary)


def vectors(points, faces):
    t = points[faces]
    require(np.all(np.isfinite(t)), "nonfinite point")
    v = np.cross(t[:,1]-t[:,0],t[:,2]-t[:,0])*.5
    require(np.all(np.linalg.norm(v,axis=1)>0), "zero area triangle")
    return v


def measure_closed(points, faces):
    top = topology(faces,len(points))
    require(top.euler==2 and not top.boundary, "expected a capped genus-zero surface")
    v = vectors(points,faces)
    total = np.linalg.norm(v,axis=1).sum()
    residue = float(np.linalg.norm(v.sum(0))/total)
    signed = float(np.einsum("ij,ij->", points[faces[:,0]]-points.mean(0),v)/3)
    require(signed > 0 and residue < 1.e-10, "inward or leaky surface")
    return dict(vertices=len(points), triangles=len(faces), edges=top.edges, euler=top.euler,
                signed_volume=signed, surface_area=float(total), area_closure=residue)


def ring_vector(ring):
    r = ring-ring.mean(0)
    return .5*np.cross(r, np.roll(r,-1,axis=0)).sum(0)


def disk(points, faces):
    top = topology(faces,len(points))
    require(top.euler==1 and len(top.boundary)==1, "expected a single disk")
    v = vectors(points, faces)
    a = np.linalg.norm(v,axis=1)
    n = unit(v.sum(0))
    require(np.all(v@n>0), "folded cap")
    center = np.average(points[faces].mean(1),weights=a,axis=0)
    perimeter = points[top.boundary[0]]
    oriented = ring_vector(perimeter)
    area = float(a.sum())
    r = np.sqrt(area/np.pi)
    closure = float(np.linalg.norm(v.sum(0)-oriented)/area)
    require(closure < 1e-10, "ring and triangles disagree")
    metrics = dict(triangles=len(faces), points=len(points), ring_vertices=len(perimeter),
                   relative_nonplanarity=float(np.max(np.abs((points-center)@n))/r),
                   projection_area_deficit=float(abs(area-np.linalg.norm(oriented))/area),
                   relative_area_vector_residual=closure,
                   min_normal_cosine=float(np.min((v@n)/a)))
    return top.boundary[0], n, center, area, metrics
