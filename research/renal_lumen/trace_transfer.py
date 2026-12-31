"""Conservative projection of a planar P1 trace onto nonmatching port triangles.

Use a common subdivision in the plane, without global normalization. Coordinates
are in mm and the scalar trace is signed outward normal speed in mm/s. Output
is integrated flow (mL/s) per *surface face*. No velocity is assigned in 3D.
"""
import numpy as np

from .rings import cross2, transport
from .surfaces import require, unit


def areas(t):
    a, b, c = t.transpose(1, 0, 2)
    area = cross2(b-a, c-a)/2
    require(np.isfinite(area).all() and area.min() > 0, "invalid or reversed triangles")
    return area


def partition(triangles):
    """Require a single oriented disk with a simple rim; sums alone can hide overlaps."""
    from scipy.spatial import cKDTree
    from .surfaces import topology
    pts, inv = np.unique(triangles.reshape(-1, 2), axis=0, return_inverse=True)
    mesh = topology(inv.reshape(-1, 3), len(pts))
    require(mesh.euler == 1 and len(mesh.boundary) == 1, "not one disk")
    # Every triangle has already been checked for positive orientation. Check
    # non-local rim contacts without allocating a quadratic matrix of edge pairs.
    a = pts[mesh.boundary[0]]
    b = np.roll(a, -1, axis=0)
    step = b-a
    scale = float(np.max(np.ptp(a, axis=0)))
    tol = 1.e-12*scale
    lengths = np.linalg.norm(step, axis=1)
    prev = np.roll(step, 1, axis=0)
    require(lengths.min() > tol and not np.any((abs(cross2(prev, step)) <= tol*scale) &
                                               ((prev*step).sum(axis=1) < 0)), "invalid rim")
    tree = cKDTree(.5*(a+b))
    pairs = tree.query_pairs(float(lengths.max()+2*tol), output_type="ndarray")
    i, j = pairs.T
    test = ((j-i) != 1) & ((j-i) != len(a)-1)
    lo, hi = np.minimum(a, b), np.maximum(a, b)
    test &= np.all((lo[i] <= hi[j]+tol) & (lo[j] <= hi[i]+tol), axis=1)
    i, j = i[test], j[test]

    def separate(m, n):
        left = cross2(step[m], a[n]-a[m])
        right = cross2(step[m], b[n]-a[m])
        d = tol*lengths[m]
        return ((left > d) & (right > d)) | ((left < -d) & (right < -d))

    require(np.all(separate(i,j) | separate(j,i)), "self-crossing rim")


def candidates(source, target):
    """AABB query. Return all potentially overlapping pairs, including edge contacts."""
    from scipy.spatial import cKDTree
    s0, s1 = source.min(axis=1), source.max(axis=1)
    t0, t1 = target.min(axis=1), target.max(axis=1)
    # Enclose every intersecting source box's center in a target-indexed square.
    radius = (np.max(t1-t0, axis=1)+np.max(s1-s0))*.5
    tree = cKDTree((s0+s1)*.5)
    groups = tree.query_ball_point((t0+t1)*.5, radius+1e-10, p=np.inf, return_sorted=True)
    left = np.concatenate(groups).astype(np.int64)
    right = np.repeat(np.arange(len(target)), [len(g) for g in groups])
    keep = np.all((s1[left] >= t0[right]) & (s0[left] <= t1[right]), axis=1)
    return left[keep], right[keep]


def halfspace(poly, size, a, b):
    """Clip rows to the left of a directed line. Carry the P1 scalar with the points."""
    n, width, _ = poly.shape
    cols = np.arange(width)[None, :]
    valid = cols < size[:, None]
    nxt = np.roll(poly, -1, axis=1)
    idx = np.arange(n)
    nxt[idx, np.maximum(0, size-1)] = poly[:, 0]
    edge = (b-a)[:, None, :]
    d = cross2(edge, poly[:, :, :2]-a[:, None])
    e = cross2(edge, nxt[:, :, :2]-a[:, None])
    # Retain a vertex on the edge only once. Intersect only strict sign changes.
    keep = valid & (d >= 0)
    cross = valid & (((d < 0) & (e > 0)) | ((d > 0) & (e < 0)))
    ends = np.cumsum(keep.astype(np.int32)+cross, axis=1)
    count = ends[:, -1]
    require(int(count.max(initial=0)) <= width+1, "invalid convex intersection")
    output = np.zeros((n, width+1, 3))
    i, j = np.nonzero(keep)
    output[i, ends[i, j]-1-cross[i, j]] = poly[i, j]
    i, j = np.nonzero(cross)
    w = d[i, j]/(d[i, j]-e[i, j])
    output[i, ends[i, j]-1] = poly[i, j] + w[:, None]*(nxt[i, j]-poly[i, j])
    return output, count


def intersect(source, values, target):
    """Compute one intersection integral per pair. Both arguments have positive winding."""
    poly = np.concatenate([source, values[:, :, None]], axis=2)
    count = np.full(len(poly), 3, dtype=np.int64)
    center = source.mean(axis=1)
    inside = np.ones(len(poly), dtype=bool)
    for k in range(3):
        a, b = target[:, k], target[:, (k+1)%3]
        inside &= cross2(b-a, center-a) >= -1e-13
        poly, count = halfspace(poly, count, a, b)
    area = np.zeros(len(poly))
    integral = np.zeros(len(poly))
    for k in range(1, 5):
        p, q, r = poly[:, 0], poly[:, k], poly[:, k+1]
        w = cross2(q[:, :2]-p[:, :2], r[:, :2]-p[:, :2])*.5
        w[count <= k+1] = 0
        require(np.all(w >= -1e-13), "nonconvex overlap")
        area += w
        integral += w*(p[:, 2]+q[:, 2]+r[:, 2])/3000
    return area, integral, inside


def transfer(source, values, target, block=16384):
    """Preserve the flux of every source element, check area coverage in both directions."""
    require(source.ndim == target.ndim == 3 and source.shape[1:] == target.shape[1:] == (3, 2)
            and values.shape == source.shape[:2] and np.isfinite(values).all()
            and len(source) and len(target) and type(block) is int and block > 0, "bad trace")
    src_area, dst_area = areas(source), areas(target)
    partition(source)
    partition(target)
    ref = src_area*values.mean(axis=1)/1000
    scale = np.sum(src_area*np.max(abs(values), axis=1))/1000
    require(np.isfinite(scale) and scale > 0, "empty flux field")
    sums, totals = np.zeros(len(source)), np.zeros(len(target))
    recovered, result = sums.copy(), totals.copy()
    owner = np.full(len(source), len(target), dtype=np.int64)
    i, j = candidates(source, target)
    positive = 0
    for start in range(0, len(i), block):
        left, right = i[start:start+block], j[start:start+block]
        a, q, inside = intersect(source[left], values[left], target[right])
        positive += int(np.count_nonzero(a > 1e-14))
        np.add.at(sums, left, a)
        np.add.at(totals, right, a)
        np.add.at(recovered, left, q)
        np.add.at(result, right, q)
        np.minimum.at(owner, left[inside], right[inside])
    src_err = float(np.max(abs(sums/src_area-1)))
    dst_err = float(np.max(abs(totals/dst_area-1)))
    local = float(np.max(abs(recovered-ref)))
    global_err = float(abs(result.sum()-ref.sum()))
    require(max(src_err, dst_err) < 1e-8 and local < scale*1e-10 and global_err < scale*1e-10
            and np.all(owner < len(target)), "incomplete trace coverage or flux")
    # A diagnostic control: give each entire source face to whichever target
    # contains its centroid. This preserves the total, but may move flux locally.
    lumped = np.bincount(owner, weights=ref, minlength=len(target))
    norm = np.sum(abs(ref))
    report = dict(source_triangles=len(source), target_triangles=len(target),
                  bbox_pairs=len(i), overlaps_above_1e_14_mm2=positive,
                  max_source_area_relative=src_err, max_target_area_relative=dst_err,
                  max_source_flux_error_ml_s=local, total_difference_ml_s=global_err,
                  input_ml_s=float(ref.sum()), output_ml_s=float(result.sum()),
                  centroid_total_ml_s=float(lumped.sum()),
                  centroid_half_l1_relative=float(.5*np.sum(abs(result-lumped))/norm) if norm else None,
                  centroid_max_face_diff_ml_s=float(np.max(abs(result-lumped))))
    return result, report


def project(grid, zone, port, template):
    """Project using the documented outward normal and the unmodified source velocity field."""
    points, triangles, velocity = template
    n = unit(np.array(port["outward_normal"]))
    c = np.array(port["centroid_mm"])
    uv = transport(n[None])[0]
    require(port["zone"] == zone and zone in (1, 2) and
            port["nominal_flux_sign"] == 2*zone-3 and points.shape == velocity.shape,
            "zone, trace or sign")
    cap = grid.xyz[grid.expected[grid.zones == zone]]-c
    vel_n = velocity@n
    require(np.max(abs((points-c)@n)) < 1e-9 and np.max(abs(cap@n)) < 1e-9
            and np.max(abs(velocity-vel_n[:, None]*n)) < 1e-9, "nonplanar or tangential template")
    source = ((points-c)@uv.T)[triangles]
    target = cap@uv.T
    flux, report = transfer(source, vel_n[triangles], target)
    require(abs(areas(target).sum()-port["area_mm2"]) < 1e-9 and
            np.all(flux*port["nominal_flux_sign"] > 0) and
            abs(flux.sum()-port["nominal_flux_sign"]) < 1e-10, "incorrect template sign or area")
    return flux, report
