"""Second calculation of every nonmatching boundary trace.

Unlike trace_transfer, discard one world coordinate, scan source boxes directly,
collect the intersection vertices from both triangles, sort cyclically and
integrate the affine interpolant at the centroid of each convex polygon.
"""
import numpy as np
from .surfaces import require


def det(a, b):
    return a[..., 0]*b[..., 1] - a[..., 1]*b[..., 0]


def in_triangle(p, t):
    e = np.roll(t, -1, axis=1) - t
    rel = p[:, :, None, :]-t[:, None, :, :]
    margin = 2.e-14*np.linalg.norm(e, axis=2)
    return np.all(det(e[:, None], rel) >= -margin[:, None, :], axis=2)


def by_vertices(a, b, u):
    """CCW triangle pairs. Input scalar u at the vertices of a, output area and integral."""
    # All inside vertices and all nine edge crossings, with coincident
    # endpoints allowed. Repetition of a vertex does not change a contour integral.
    p = a[:, :, None, :]
    q = b[:, None, :, :]
    e = np.roll(p, -1, axis=1)-p
    f = np.roll(q, -1, axis=2)-q
    den = det(e, f)
    good = np.abs(den) > 1.e-18
    den = np.where(good, den, 1.)
    t, s = det(q-p, f)/den, det(q-p, e)/den
    hit = good & (t >= 0) & (t <= 1) & (s >= 0) & (s <= 1)
    xy = np.concatenate((a, b, (p + e*t[..., None]).reshape(-1, 9, 2)), axis=1)
    take = np.column_stack((in_triangle(a, b), in_triangle(b, a), hit.reshape(-1, 9)))
    out = np.zeros((len(a), 2))
    use = np.flatnonzero(take.sum(axis=1) >= 3)
    if not len(use):
        return out
    points, ok = xy[use], take[use]
    center = np.sum(points*ok[:, :, None], axis=1)/ok.sum(axis=1)[:, None]
    z = points-center[:, None]
    angle = np.where(ok, np.arctan2(z[:, :, 1], z[:, :, 0]), np.inf)
    order = np.argsort(angle, axis=1)
    # Move unused slots to the first corner, closing each polygon.
    order = np.where(np.arange(15)[None, :] < ok.sum(axis=1)[:, None], order, order[:, :1])
    ring = np.take_along_axis(z, order[:, :, None], axis=1)
    next_point = np.roll(ring, -1, axis=1)
    w = det(ring, next_point)
    twice = w.sum(axis=1)
    keep = twice > 2.e-17
    ids = use[keep]
    # The centroid formula evaluates the integral without triangulating the polygon.
    centroid = center[keep] + (w[:, :, None]*(ring+next_point)).sum(axis=1)[keep]/(3*twice[keep, None])
    v0, v1, v2 = a[ids].transpose(1, 0, 2)
    d = det(v1-v0, v2-v0)
    require(np.all(d > 0), "inverted input")
    l1 = det(centroid-v0, v2-v0)/d
    l2 = det(v1-v0, centroid-v0)/d
    mean = np.einsum("ij,ij->i", np.column_stack((1-l1-l2, l1, l2)), u[ids])
    out[ids, 0] = twice[keep]/2
    out[ids, 1] = twice[keep]*mean/2
    return out


def face_check(source, target, velocity, normal, expected):
    """World-space input for one reviewed port. No source/target adjacency assumed."""
    normal = np.asarray(normal)
    k = int(np.argmax(abs(normal)))
    i, j = (k+1)%3, (k+2)%3
    if normal[k] < 0:
        i, j = j, i
    origin = target[0, 0]
    src, dst = [(tri-origin)[:, :, [i, j]] for tri in (source, target)]
    speed = velocity@normal
    factor = 1/abs(normal[k])
    lo, hi = src.min(axis=1).T.copy(), src.max(axis=1).T.copy()
    a, b = dst.min(axis=1), dst.max(axis=1)
    groups = [np.flatnonzero((hi[0] >= x) & (lo[0] <= u) & (hi[1] >= y) & (lo[1] <= v))
              for (x, y), (u, v) in zip(a, b, strict=True)]
    left = np.concatenate(groups)
    right = np.repeat(np.arange(len(dst)), [len(g) for g in groups])
    totals = np.zeros((len(dst), 2))
    for row in range(0, len(left), 8192):
        p, q = left[row:row+8192], right[row:row+8192]
        np.add.at(totals, q, by_vertices(src[p], dst[q], speed[p]))
    area = .5*np.linalg.norm(np.cross(target[:, 1]-target[:, 0], target[:, 2]-target[:, 0]), axis=1)
    area_error = float(np.max(abs(factor*totals[:, 0]/area-1)))
    flux = factor*totals[:, 1]/1000
    delta = float(np.max(abs(flux-expected)))
    l1 = float(np.sum(abs(flux-expected)))
    require(area_error < 1.e-9 and np.isfinite(delta) and delta < 1.e-11 and l1 < 1.e-9,
            "independent projection mismatch")
    return dict(faces=len(dst), dropped_coordinate="XYZ"[k], source_triangles=len(src),
                max_relative_area=area_error, max_face_diff_ml_s=delta,
                total_abs_difference_ml_s=l1, integrated_ml_s=float(flux.sum()))
