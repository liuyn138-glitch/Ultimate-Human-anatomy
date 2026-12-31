"""Geometric volume fixtures for the four *synthetic* renal surface patches.

The fixed wall uses a cyclic diagonal convention. Each planar disk is first
subdivided into annuli. Directed edges agree across triangles, even across the
angular seam. Three tetrahedra per triangular prism then share the same split.
There is no nearest-neighbour association or inferred vascular connection.
"""
from dataclasses import dataclass
from itertools import combinations

import numpy as np

from .rings import polygon, transport, triangles
from .surfaces import require, unit, vectors

# Positive oriented tetrahedron. Row j is the OUTWARD face opposite local vertex j.
OPPOSITE = np.array([[1, 2, 3], [0, 3, 2], [0, 1, 3], [0, 2, 1]])
PAIRS = np.array(list(combinations(range(4), 2)))
LAYERS = tuple(range(1, 17))


@dataclass
class Slab:
    xyz: np.ndarray
    cells: np.ndarray
    expected: np.ndarray
    zones: np.ndarray
    point_ids: np.ndarray
    wall_ids: np.ndarray


@dataclass
class Incidence:
    # Boundary rows are in the same order as Slab.expected.
    owner: np.ndarray
    opposite: np.ndarray
    neighbor: np.ndarray
    boundary: np.ndarray
    zone: np.ndarray


def disk_layout(n, count):
    """Ordered indices for splitting wedges, and the sign of each planar triangle."""
    require(type(n) is int and type(count) is int and 3 <= n <= 512 and
            1 <= count <= n//3, "invalid disk sampling")
    sizes = [1] + [(n*k+count//2)//count for k in range(1, count+1)]
    offsets = np.cumsum([0] + sizes, dtype=np.int64)
    faces = []
    for ring, b in enumerate(sizes[1:], 1):
        a = sizes[ring-1]
        i = j = 0
        while (ring > 1 and i < a) or j < b:
            inside = offsets[ring-1] + i % a
            outside = offsets[ring] + j % b
            # Advance the edge whose angular midpoint comes first. All ring
            # edges run in positive angular order, all spokes point outward.
            if ring == 1 or (2*j+1)*a < (2*i+1)*b:
                faces.append((inside, outside, offsets[ring]+(j+1)%b, 1))
                j += 1
            else:
                faces.append((inside, offsets[ring-1]+(i+1)%a, outside, -1))
                i += 1
    require(len(faces) == 2*sum(sizes)-n-2, "disk Euler mismatch")
    return sizes, np.array(faces, dtype=np.int64)


def fill(x, axis, stations, n, count):
    """Retain every wall vertex and diagonal. The new caps span the old polygons."""
    require(isinstance(stations, int) and 2 <= stations <= 1000 and
            x.shape == (stations*n+2, 3) and np.isfinite(x).all(), "input layout")
    sizes, top = disk_layout(n, count)
    m = sum(sizes)
    ax = unit(np.asarray(axis, float))
    rings = x[:-2].reshape(stations, n, 3)
    height = (rings - x[0]) @ ax
    require(np.max(np.ptp(height, axis=1)) < 1e-9 and
            np.min(np.diff(height[:, 0])) > 1e-8, "unordered or nonplanar rings")
    basis = transport(ax[None])[0]
    centers = []
    for ring in rings:
        area, c = polygon((ring-ring[0]) @ basis.T)
        require(area > 0, "reversed ring")
        centers.append(ring[0] + c @ basis)
    centers = np.asarray(centers)
    require(np.allclose(centers[[0, -1]], x[-2:], rtol=0, atol=1e-9), "end center mismatch")
    centers[[0, -1]] = x[-2:]
    sections = [centers[:, None]]
    for k, size in enumerate(sizes[1:-1], 1):
        i, part = np.divmod(np.arange(size)*n, size)
        w = (part/size)[None, :, None]
        target = rings[:, i]*(1-w) + rings[:, (i+1)%n]*w
        sections.append(centers[:, None] + (k/count)*(target-centers[:, None]))
    points = np.concatenate(sections + [rings], axis=1).reshape(-1, 3)
    old = np.full((stations, m), -1, dtype=np.int64)
    old[:, -n:] = np.arange(n*stations).reshape(stations, n)
    old[[0, -1], 0] = [stations*n, stations*n+1]
    a, b, c, sign = top.T
    local = np.stack([np.column_stack(row) for row in
                      ((a,b,c,c+m), (a,b,c+m,b+m), (a,a+m,b+m,c+m))], axis=1)
    # Order is fixed by the combinatorial disk, never by a measured determinant.
    local[sign < 0] = local[sign < 0][:, :, [0, 2, 1, 3]]
    cells = (local.reshape(1, -1, 4) + np.arange(stations-1)[:, None, None]*m).reshape(-1, 4)
    disk = top[:, :3].copy()
    disk[sign < 0] = disk[sign < 0][:, [0, 2, 1]]
    walls = triangles(stations, n)[0]
    wall = (walls//n)*m + (m-n) + walls%n
    surface = np.vstack((wall, disk[:, [0, 2, 1]], disk+(stations-1)*m))
    zones = np.repeat([0, 1, 2], [len(wall), len(disk), len(disk)]).astype(np.int32)
    ids = np.where(zones == 0, np.arange(len(zones)), -1)
    return Slab(points, cells, surface, zones, old.ravel(), ids)


def shape(x, cells):
    """Positive volumes in mm^3, normalized mean ratios (1 for a regular tet)."""
    p = x[cells]
    u, v, w = (p[:, 1:]-p[:, :1]).transpose(1, 0, 2)
    volume = np.einsum("ij,ij->i", u, np.cross(v, w))/6
    require(np.all(np.isfinite(volume)) and volume.min() > 0, "inverted or degenerate tet")
    lengths = np.zeros(len(cells))
    for i, j in PAIRS:
        d = p[:, i] - p[:, j]
        lengths += np.einsum("ij,ij->i", d, d)
    q = 12*(3*volume)**(2/3)/lengths
    require(np.all((q > 0) & (q <= 1+1e-12)), "element quality")
    return volume, q


def search(x, axis, stations, n, trials=LAYERS):
    """Maximize the worst mean ratio within this finite family, smaller count breaks ties."""
    grid, records, best = None, [], None
    for layers in trials:
        sample = fill(x, axis, stations, n, layers)
        vol, q = shape(sample.xyz, sample.cells)
        row = dict(layers=layers, points=len(sample.xyz), tetrahedra=len(vol),
                   volume_mm3=float(vol.sum()), min_cell_mm3=float(vol.min()),
                   min_mean_ratio=float(q.min()), p01_mean_ratio=float(np.quantile(q, .01)),
                   median_mean_ratio=float(np.median(q)))
        records.append(row)
        key = (row["min_mean_ratio"], -layers)
        if best is None or key > best:
            best, grid = key, sample
    require(grid is not None, "no radial trials")
    return grid, -best[1], records


def keys(f, n):
    require(np.issubdtype(f.dtype, np.signedinteger) and f.ndim == 2 and f.shape[1] == 3 and
            f.min() >= 0 and f.max() < n <= 2**20, "triangle indices")
    a, b, c = np.sort(f.astype(np.int64), axis=1).T
    require(np.all((a < b) & (b < c)), "repeated face node")
    return (a*n+b)*n+c


def winding(f):
    a, b, c = f.T
    return (a < b) ^ (b < c) ^ (c < a)


def incidence(grid):
    """Pair by exact node identities. Reject unmatched, misoriented or nonmanifold faces."""
    from scipy.sparse import csr_matrix
    from scipy.sparse.csgraph import connected_components
    x, t, outer = grid.xyz, grid.cells, grid.expected
    require(t.ndim == 2 and t.shape[1] == 4 and np.issubdtype(t.dtype, np.signedinteger)
            and t.min() == 0 and t.max() == len(x)-1 and len(np.unique(t)) == len(x),
            "volume connectivity")
    f = t[:, OPPOSITE].reshape(-1, 3)
    codes = keys(f, len(x))
    order = np.argsort(codes)
    ranked = codes[order]
    require(np.all(ranked[:-2] != ranked[2:]), "more than two incident cells")
    twins = ranked[:-1] == ranked[1:]
    a, b = order[:-1][twins], order[1:][twins]
    require(np.all(winding(f[a]) != winding(f[b])) and np.all(a//4 != b//4),
            "internal winding or repeated owner")
    nbr = np.full(len(f), -1, dtype=np.int64)
    nbr[a], nbr[b] = b//4, a//4
    exterior = np.flatnonzero(nbr == -1)
    expect = keys(outer, len(x))
    require(len(exterior) == len(outer) == len(np.unique(expect)), "boundary count")
    ordered = exterior[np.argsort(codes[exterior])]
    ids = ordered[np.argsort(np.argsort(expect))]
    require(np.array_equal(codes[ids], expect) and
            np.array_equal(winding(f[ids]), winding(outer)), "boundary mismatch")
    link = csr_matrix((np.ones(len(a)), (a//4, b//4)), shape=(len(t), len(t)))
    require(connected_components(link, directed=False, return_labels=False) == 1,
            "disconnected tetrahedra")
    p, q = PAIRS.T
    edges = np.minimum(t[:, p], t[:, q])*np.int64(len(x)) + np.maximum(t[:, p], t[:, q])
    require(len(x)-len(np.unique(edges))+len(exterior)+len(a)-len(t) == 1, "volume Euler mismatch")
    index = np.full(len(f), -1, dtype=np.int64)
    index[ids] = np.arange(len(ids))
    tags = np.full(len(f), -1, dtype=np.int32)
    tags[ids] = grid.zones
    return Incidence(ids//4, ids%4, nbr.reshape(-1, 4), index.reshape(-1, 4), tags.reshape(-1, 4))


def check_source(grid, mesh, segment):
    """Match wall triples and both rim polygons to the tagged proxy by identity."""
    from .surfaces import measure_closed
    from .trunks import cap_geometry
    x, f, z, source = mesh
    pts, outer = grid.xyz, grid.expected
    old, tags, walls = grid.point_ids, grid.zones, grid.wall_ids
    require(np.all((old >= -1) & (old < len(x))) and
            np.array_equal(np.sort(old[old >= 0]), np.arange(len(x))) and
            np.array_equal(x[old[old >= 0]], pts[old >= 0]), "point identity")
    require(np.all(source == 0) and set(tags.tolist()) == {0, 1, 2} and
            np.array_equal(walls[tags == 0], np.flatnonzero(z == 0)) and
            np.all(walls[tags != 0] == -1) and
            np.array_equal(old[outer[tags == 0]], f[z == 0]), "wall provenance")
    used, inv = np.unique(outer, return_inverse=True)
    closed = measure_closed(pts[used], inv.reshape(-1, 3))
    ref = segment["proxy"]
    require(abs(closed["signed_volume"]/ref["signed_volume"] - 1) < 1e-10 and
            abs(closed["surface_area"]/ref["surface_area"] - 1) < 1e-10, "boundary measurements")
    for tag, port in enumerate(segment["ports"], 1):
        ring, normal, center, area = cap_geometry(pts, outer[tags == tag])
        indices = old[ring]
        # Cyclic starting vertex may change, orientation may not.
        k = np.flatnonzero(indices == port["ring_indices"][0])
        require(port["zone"] == tag and len(k) == 1 and
                np.array_equal(np.roll(indices, -int(k[0])), port["ring_indices"]) and
                np.linalg.norm(normal-port["outward_normal"]) < 1e-10 and
                np.linalg.norm(center-port["centroid_mm"]) < 1e-9 and
                abs(area/port["area_mm2"]-1) < 1e-10, "rim, plane, or label changed")
    return closed


def affine_check(grid, inc, volumes):
    """Discrete divergence theorem with orientation-sensitive synthetic linear probes."""
    xyz, cells = grid.xyz, grid.cells
    pts = xyz - xyz.mean(axis=0)
    f = cells[:, OPPOSITE].reshape(-1, 3)
    a = vectors(pts, f)
    c = pts[f].mean(axis=1)
    closure = np.max(np.linalg.norm(a.reshape(-1, 4, 3).sum(axis=1), axis=1))
    require(closure < 1e-10, "cell vector closure")
    # For all nine linear coordinate fields e_i*x_j the face integral gives
    # delta(i,j)*volume. The three constant fields are checked by area closure.
    moments = np.einsum("nki,nkj->nij", a.reshape(-1, 4, 3), c.reshape(-1, 4, 3))
    err = np.max(abs(moments/volumes[:, None, None]-np.eye(3)))
    b = inc.owner*4+inc.opposite
    external = (a[b].T@c[b])/volumes.sum()
    global_err = np.max(abs(external-np.eye(3)))
    require(err < 1e-9 and global_err < 1e-10, "first moment mismatch")
    return dict(max_cell_area_closure_mm2=float(closure), max_cell_affine_residual=float(err),
                boundary_affine_residual=float(global_err), probes=12)


def dihedrals(grid):
    """Check all six interior angles independently by face normals and edge projections."""
    data = grid.xyz[grid.cells]
    v = vectors(grid.xyz, grid.cells[:, OPPOSITE].reshape(-1, 3)).reshape(-1, 4, 3)
    normals = v/np.linalg.norm(v, axis=2, keepdims=True)
    error = 0.
    minimum = np.full(len(data), 180.)
    maximum = np.zeros(len(data))
    diagnostic = np.full(len(data), 180.)
    for i, j in PAIRS:
        a, b = [u for u in range(4) if u not in (i, j)]
        d = data[:, b]-data[:, a]
        d /= np.linalg.norm(d, axis=1, keepdims=True)
        p = data[:, i]-data[:, a]
        q = data[:, j]-data[:, a]
        p -= np.sum(p*d, axis=1, keepdims=True)*d
        q -= np.sum(q*d, axis=1, keepdims=True)*d
        interior = np.degrees(np.arctan2(np.linalg.norm(np.cross(p, q), axis=1), np.sum(p*q, axis=1)))
        cosine = np.clip(np.sum(normals[:, i]*normals[:, j], axis=1), -1, 1)
        reference = np.degrees(np.arccos(-cosine))
        error = max(error, float(np.max(abs(interior-reference))))
        minimum = np.minimum(minimum, interior)
        maximum = np.maximum(maximum, interior)
        # VTK 9.5.2 / Verdict reports the minimum between ordered face normals,
        # whose signs alternate relative to our consistently outward normals.
        diagnostic = np.minimum(diagnostic, np.degrees(np.arccos((-1)**int(i+j)*cosine)))
    require(error < 1e-8 and minimum.min() > 0 and maximum.max() < 180, "dihedral check")
    return minimum, maximum, diagnostic, error
