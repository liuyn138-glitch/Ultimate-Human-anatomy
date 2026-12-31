"""Exact mesh inventory and vertex graph statistics. Runs inside Blender's Python."""
import hashlib
import numpy as np


def values(items, key, length, dtype=np.int32):
    a = np.empty(length, dtype=dtype)
    items.foreach_get(key, a)
    return a


def signature(mesh):
    coordinates = values(mesh.vertices, "co", 3*len(mesh.vertices), np.float32)
    indices = values(mesh.loops, "vertex_index", len(mesh.loops))
    starts = values(mesh.polygons, "loop_start", len(mesh.polygons))
    h = hashlib.sha256()
    for data in (coordinates, indices, starts):
        h.update(data)
    return h.hexdigest()


def stats(mesh):
    # Each boundary edge has one incident face. Branch edges have more than two.
    n, ne = len(mesh.vertices), len(mesh.edges)
    links = values(mesh.edges, "vertices", ne*2).reshape((-1, 2))
    count = np.bincount(values(mesh.loops, "edge_index", len(mesh.loops)), minlength=ne)
    coords = values(mesh.vertices, "co", n*3, np.float32).reshape((-1, 3))
    if not np.isfinite(coords).all():
        raise ValueError("non-finite mesh")
    # Parallel union of endpoint labels followed by path compression.
    labels = np.arange(n, dtype=np.int32)
    while True:
        a, b = labels[links].T
        if np.array_equal(a, b):
            break
        np.minimum.at(labels, np.maximum(a,b), np.minimum(a,b))
        while not np.array_equal(labels, labels[labels]):
            labels = labels[labels]
    return dict(vertices=n, edges=ne, faces=len(mesh.polygons),
                vertex_components=len(np.unique(labels)),
                nonmanifold_edges=int(np.sum(count != 2)),
                boundary_edges=int(np.sum(count == 1)), wire_edges=int(np.sum(count == 0)),
                multi_face_edges=int(np.sum(count > 2)),
                bounds=[coords.min(axis=0).tolist(), coords.max(axis=0).tolist()],
                signature=signature(mesh))


def check_axes(inventory):
    def midpoint(key):
        return np.mean(inventory[key]["bounds"], axis=0)
    pairs = [("FJ3145","FJ3147"), ("FJ2046","FJ2038")]
    if "FJ3259" in inventory:
        pairs.extend([("FJ3259","FJ3365"), ("FJ3262","FJ3368")])
        if not (midpoint("FJ3290")[1] < midpoint("FJ3168")[1] and
                midpoint("FJ3290")[2] > midpoint("FJ3145")[2] > midpoint("FJ3259")[2]):
            raise ValueError("anterior or superior landmarks disagree")
    for left, right in pairs:
        if not midpoint(left)[0] > 0 > midpoint(right)[0]:
            raise ValueError("check L/R coordinate frame "+left)
    return {k:midpoint(k).tolist() for k in inventory
            if k in {x for pair in pairs for x in pair} | {"FJ3290","FJ3168"}}
