"""Joint end-plane trials on disconnected BP3D hypotheses. All distances in mm."""
from dataclasses import dataclass

import numpy as np

from .cuts import section
from .rings import Section, Track, loft
from .surfaces import require, unit
from .trunks import N, STATIONS, SCALE, sections, cap_geometry


# Entries retain the same order as plane-tests.json in alpha.1.
MENU = (("base", 0),) + tuple(
    (kind, value)
    for kind, values in (
        ("shift_mm", (-2, -1, -.5, .5, 1, 2)),
        ("tilt_u_deg", (-10, -5, 5, 10)),
        ("tilt_v_deg", (-10, -5, 5, 10)),
    )
    for value in values
)


@dataclass(frozen=True)
class Plane:
    origin: np.ndarray
    axis: np.ndarray

    @classmethod
    def create(cls, origin, axis):
        p = np.asarray(origin, dtype=float)
        n = np.asarray(axis, dtype=float)
        require(p.shape == n.shape == (3,) and np.isfinite(p).all()
                and np.isfinite(n).all(), "invalid plane data")
        return cls(p, unit(n))

    def signed(self, x):
        return (np.asarray(x) - self.origin) @ self.axis


@dataclass
class End:
    plane: Plane
    area: float
    xyz: np.ndarray
    below: float


def below_volume(mesh, plane):
    """Oriented volume on the negative side of a transverse plane.

    With the tetrahedral apex ON the cut plane, a closing cap contributes
    zero. For each original triangular patch the retained signed volume
    fraction equals its retained area fraction, including on concave solids.
    """
    d = plane.signed(mesh.xyz)
    require(np.min(abs(d)) > 1e-10 * max(1., np.ptp(mesh.xyz, axis=0).max()),
            "ambiguous plane through a vertex")
    v = d[mesh.faces]
    keep = v < 0
    count = keep.sum(axis=1)
    fraction = (count == 3).astype(float)
    for num in (1, 2):
        mask = count == num
        w = v[mask]
        lone = (w < 0) if num == 1 else (w > 0)
        a = w[lone]
        b, c = w[~lone].reshape(-1, 2).T
        little = (a / (a - b)) * (a / (a - c))
        fraction[mask] = little if num == 1 else 1. - little
    a, b, c = (mesh.xyz - plane.origin)[mesh.faces].transpose(1, 0, 2)
    det = np.einsum("ij,ij->i", a, np.cross(b, c))
    return float(fraction @ det / 6.)


def endpoint(mesh, plane, source):
    r = section(mesh, plane.origin, plane.axis)
    require(abs(r.area - source["area_mm2"]) < 1e-9 and
            np.linalg.norm(r.center - source["centroid_mm"]) < 1e-9 and
            r.xyz.shape == np.shape(source["coordinates_mm"]) and
            np.max(abs(r.xyz - source["coordinates_mm"])) < 1e-9,
            "end trace mismatch")
    return End(plane, r.area, r.xyz, below_volume(mesh, plane))


def ordered(mesh, first, last):
    """Exclude crossing cuts on this connected source before subtracting volumes."""
    a, b = first.plane, last.plane
    require(a.axis @ b.axis > 0., "inconsistent cut directions")
    # Signed distance is affine along every edge of each plane intersection.
    # Exclude both the forbidden wedge and the intersection of the planes.
    margin = min(float(a.signed(last.xyz).min()), float(-b.signed(first.xyz).max()))
    require(margin > 1e-8 and not ((a.signed(mesh.xyz) < 0) &
                                   (b.signed(mesh.xyz) > 0)).any(), "unordered cuts")
    require(last.below > first.below, "nonpositive cut volume")
    return margin


def family(first, last, weights):
    """Planes given by (1-t)*signed_in + t*signed_out = 0."""
    t = np.asarray(weights, dtype=float)
    require(t.ndim == 1 and len(t) > 0 and np.isfinite(t).all() and
            t.min() >= 0 and t.max() <= 1 and first.axis @ last.axis > 0.,
            "invalid plane family")
    u = t[:, None]
    v = (1. - u) * first.axis + u * last.axis
    p = (1. - u) * first.origin + u * last.origin
    d = (1. - t) * first.signed(p) + t * last.signed(p)
    sq = np.einsum("ij,ij->i", v, v)
    p -= (d / sq)[:, None] * v
    return p, v, np.sqrt(sq)


def tube(mesh, first, last, *, baseline=False, stations=STATIONS, samples=N):
    """One trial. A closed oriented mesh still needs intersection/containment tests."""
    require(type(stations) is int and 2 <= stations <= 200 and
            type(samples) is int and 3 <= samples <= 400, "sampling bounds")
    a, b = first.plane, last.plane
    margin = ordered(mesh, first, last)
    if baseline:
        # Use exactly the previous arithmetic so all 4 reference controls
        # compare byte for byte after reopening the public PolyData files.
        require(a.axis @ unit(b.origin - a.origin) > 1 - 1e-12 and
                a.axis @ b.axis > 1 - 1e-12, "baseline must be axial")
        tr, seq, loops = sections(mesh, (a.origin, b.origin), stations)
    else:
        points, normals, _ = family(a, b, np.linspace(0, 1, stations))
        tr = Track.create(points, normals)
        loops = [section(mesh, p, n) for p, n in zip(points, tr.tangents, strict=True)]
        seq = [Section(k, (r.xyz - points[k]) @ tr.basis[k].T) for k, r in enumerate(loops)]
    for r in loops[1:-1]:
        require(a.signed(r.xyz).min() > 0 and b.signed(r.xyz).max() < 0,
                "out-of-order intermediate ring")
    x, parts, metrics = loft(tr, seq, samples, SCALE)
    f = np.vstack(parts)
    cap_areas = []
    for idx, (sign, end) in enumerate(((-1, first), (1, last)), 1):
        _, normal, c, area = cap_geometry(x, parts[idx])
        require(normal @ end.plane.axis * sign > 1 - 1e-10 and
                abs(end.plane.signed(c)) < 1e-9, "cap direction or offset")
        cap_areas.append(area)
    require(a.signed(x).min() > -1e-9 and b.signed(x).max() < 1e-9, "outside end planes")
    reference = last.below - first.below
    volume = metrics["signed_volume"]
    return (x, f), dict(
        min_end_margin_mm=margin,
        reference_mm3=reference,
        volume_mm3=volume,
        relative_volume_change_from_scaled_source=volume / (SCALE ** 2 * reference) - 1.,
        cap_mm2=cap_areas,
        area_closure=metrics["area_closure"],
    )
