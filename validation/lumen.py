"""R4: centreline and lumen radius of an artery in a contrast-enhanced CT volume.

Positions are millimetres (z, y, x) from the first voxel; x grows to the
patient's left, y to the back, z to the head. Steps:

1. centreline(): cheapest path inside the bright lumen from a point near the
   kidney to the aorta, then re-centred on the cross-sections;
2. sections perpendicular to the centreline, one per millimetre;
3. three radius estimates per section: fit() models a lumen of known brightness
   with a thin wall, blurred by the scanner; rays() finds the half-height of the
   edge in 48 directions; threshold() counts pixels above one level.

fit() is the main result, the other two are comparisons. See
reports/claude/R4.md. Needs NumPy and SciPy.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np
from scipy import ndimage, optimize, sparse, stats
from scipy.sparse import csgraph

WALL_HU, WALL_MM = 40.0, 1.0   # assumed vessel wall: soft tissue, one millimetre
HALF, PIXEL = 8.0, 0.5         # cross-section: half width and sampling in mm


class LumenError(ValueError):
    """The vessel cannot be measured here."""


@dataclass(frozen=True)
class Volume:
    data: np.ndarray           # Hounsfield units, axes z, y, x
    spacing: np.ndarray        # mm

    @classmethod
    def load(cls, path: Path) -> "Volume":
        about = json.loads(path.with_suffix(".json").read_text(encoding="utf-8"))
        return cls(np.load(path.with_suffix(".npy"), mmap_mode="r"), np.array(about["spacing_zyx_mm"]))

    def box(self, low: np.ndarray, high: np.ndarray) -> tuple["Volume", np.ndarray]:
        """Copy of a part of the volume and the position of its first voxel."""
        a = np.maximum(np.floor(np.asarray(low) / self.spacing).astype(int), 0)
        b = np.minimum(np.ceil(np.asarray(high) / self.spacing).astype(int) + 1, self.data.shape)
        if (b - a < 4).any():
            raise LumenError("the region lies outside the volume")
        part = np.array(self.data[a[0]:b[0], a[1]:b[1], a[2]:b[2]], dtype=np.float32)
        return Volume(part, self.spacing), a * self.spacing

    def at(self, points: np.ndarray, order: int = 1) -> np.ndarray:
        """Interpolated values; points has shape (..., 3)."""
        where = np.moveaxis(np.asarray(points) / self.spacing, -1, 0)
        return ndimage.map_coordinates(self.data, where, order=order, mode="nearest")


# --------------------------------------------------------------------------
# Path
# --------------------------------------------------------------------------

def cheapest_path(v: Volume, start: np.ndarray, goal: np.ndarray, blood: float, step: float = 0.8, margin: float = 25.0, low: float = 0.45) -> np.ndarray:
    """From a point in the artery to the interior of the aorta around goal.

    Voxels brighter than WALL + low (blood - WALL) are open; the cost of a step
    falls with the distance to the wall, so the path runs in the middle.
    """
    start, goal = np.asarray(start, float), np.asarray(goal, float)
    part, origin = v.box(np.minimum(start, goal) - margin, np.maximum(start, goal) + margin)
    extent = (np.array(part.data.shape) - 1) * part.spacing
    axes = [np.arange(0, e + 1e-9, step) for e in extent]
    shape = tuple(len(a) for a in axes)
    fine = part.at(np.stack(np.meshgrid(*axes, indexing="ij"), axis=-1))
    open_ = fine > WALL_HU + low * (blood - WALL_HU)
    depth = ndimage.distance_transform_edt(open_, sampling=step)
    aorta = (depth > 4.5) & _ball(shape, (goal - origin) / step, 14 / step)
    first = _nearest(open_, (start - origin) / step, 5 / step)
    if first is None or not aorta.any():
        raise LumenError("no open lumen at the seed" if first is None else "the aorta was not found")
    number = np.full(shape, -1)
    number[open_] = np.arange(open_.sum())
    price = 1 / (depth + 0.3) ** 2
    rows, cols, costs = [], [], []
    for move in np.ndindex(3, 3, 3):
        d = np.array(move) - 1
        if tuple(d) <= (0, 0, 0):
            continue
        here = tuple(slice(max(0, -k), n - max(0, k)) for k, n in zip(d, shape))
        there = tuple(slice(max(0, k), n - max(0, -k)) for k, n in zip(d, shape))
        both = open_[here] & open_[there]
        rows.append(number[here][both])
        cols.append(number[there][both])
        costs.append(step * np.linalg.norm(d) * 0.5 * (price[here][both] + price[there][both]))
    n = int(open_.sum())
    graph = sparse.csr_matrix((np.concatenate(costs), (np.concatenate(rows), np.concatenate(cols))), shape=(n, n))
    distance, before = csgraph.dijkstra(graph, directed=False, indices=number[first], return_predecessors=True)
    ends = number[aorta & open_]
    end = ends[np.argmin(distance[ends])]
    if not np.isfinite(distance[end]):
        raise LumenError("the lumen is interrupted between the seed and the aorta")
    where = np.argwhere(open_)
    path = [end]
    while path[-1] != number[first]:
        path.append(before[path[-1]])
    return where[path] * step + origin


def _ball(shape: tuple[int, ...], centre: np.ndarray, radius: float) -> np.ndarray:
    grid = np.ogrid[tuple(slice(0, n) for n in shape)]
    return sum((g - c) ** 2 for g, c in zip(grid, centre)) <= radius ** 2


def _nearest(mask: np.ndarray, centre: np.ndarray, radius: float) -> tuple[int, ...] | None:
    found = np.argwhere(mask & _ball(mask.shape, centre, radius))
    return tuple(found[np.argmin(((found - centre) ** 2).sum(1))]) if len(found) else None


def resample(points: np.ndarray, spacing: float = 1.0, smooth: float = 2.0) -> tuple[np.ndarray, np.ndarray]:
    """Points at equal arc length and unit tangents; smooth is a Gaussian width in mm."""
    points = np.asarray(points, float)
    for _ in range(2):
        s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(points, axis=0), axis=1))])
        keep = np.concatenate([[True], np.diff(s) > 1e-9])
        fine = np.arange(0, s[-1], 0.25)
        points = np.stack([np.interp(fine, s[keep], c[keep]) for c in points.T], axis=1)
        if smooth > 0:
            # Mirror through the end points so that they stay in place.
            pad = int(4 * smooth / 0.25)
            pad = min(pad, len(points) - 1)
            wide = np.concatenate([2 * points[0] - points[pad:0:-1], points, 2 * points[-1] - points[-2:-pad - 2:-1]])
            points = ndimage.gaussian_filter1d(wide, smooth / 0.25, axis=0)[pad:pad + len(points)]
            smooth = 0
    s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(points, axis=0), axis=1))])
    at = np.arange(0, s[-1], spacing)
    tangent = np.gradient(points, s, axis=0)
    line = np.stack([np.interp(at, s, c) for c in points.T], axis=1)
    t = np.stack([np.interp(at, s, c) for c in tangent.T], axis=1)
    return line, t / np.linalg.norm(t, axis=1, keepdims=True)


def frame(t: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Two unit vectors perpendicular to t; the second one is as horizontal as possible."""
    a = np.array([1.0, 0, 0]) if abs(t[0]) < 0.9 else np.array([0, 1.0, 0])
    a = a - (a @ t) * t
    a /= np.linalg.norm(a)
    return a, np.cross(t, a)


GRID = np.arange(-HALF, HALF + PIXEL / 2, PIXEL)
U, W = np.meshgrid(GRID, GRID, indexing="ij")


def section(v: Volume, centre: np.ndarray, t: np.ndarray) -> np.ndarray:
    a, b = frame(t)
    return v.at(centre + U[..., None] * a + W[..., None] * b)


# --------------------------------------------------------------------------
# Radius of one section
# --------------------------------------------------------------------------

@lru_cache(maxsize=1)
def _disc_table() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Unit disc of radius r blurred by a unit Gaussian, at distance d: P(|N(d, 1)| < r) in two dimensions."""
    r, d = np.arange(0, 24.01, 0.1), np.arange(0, 30.01, 0.1)
    return r, d, stats.ncx2.cdf(r[:, None] ** 2, 2, d[None, :] ** 2)


def blurred(u: np.ndarray, w: np.ndarray, a: float, b: float, angle: float, blur: np.ndarray) -> np.ndarray:
    """Ellipse with half axes a, b after blurring with covariance blur (mm^2).

    In coordinates where the blur is a unit circle the ellipse is still an
    ellipse. Far from the centre it is replaced by the disc with the radius it
    has in that direction, near the centre by the disc of equal area. Exact for
    a circle there; otherwise within 0.03 for half axes that differ by a quarter.
    """
    values, vectors = np.linalg.eigh(blur)
    shrink = vectors @ np.diag(values ** -0.5) @ vectors.T
    p, q = shrink[0, 0] * u + shrink[0, 1] * w, shrink[1, 0] * u + shrink[1, 1] * w
    turn = np.array([[math.cos(angle), -math.sin(angle)], [math.sin(angle), math.cos(angle)]])
    stretch = turn @ np.diag([a * a, b * b]) @ turn.T
    form = np.linalg.inv(shrink @ stretch @ shrink.T)
    d = np.sqrt(p * p + q * q)
    along = form[0, 0] * p * p + 2 * form[0, 1] * p * q + form[1, 1] * q * q
    r = np.sqrt((d * d + 2) / (along + 2 * math.sqrt(np.linalg.det(form))))
    grid_r, grid_d, table = _disc_table()
    return ndimage.map_coordinates(table, [r / grid_r[1], d / grid_d[1]], order=1, mode="nearest")


@dataclass(frozen=True)
class Blur:
    """Standard deviations of the scanner's point spread in mm."""

    plane: float
    axis: float

    def across(self, t: np.ndarray) -> np.ndarray:
        """Covariance in the plane perpendicular to t, in the frame of section()."""
        m = np.stack(frame(t))
        return m @ np.diag([self.axis ** 2, self.plane ** 2, self.plane ** 2]) @ m.T


@dataclass(frozen=True)
class Fit:
    radius: float              # of the circle with the same area
    ratio: float               # small over large half axis
    offset: tuple[float, float]
    residual: float            # HU, root mean square near the edge
    ok: bool


def fit(image: np.ndarray, blood: float, blur: np.ndarray, guess: float = 2.5, noise: float = 0.0, wall: tuple[float, float] = (WALL_HU, WALL_MM)) -> Fit:
    """Least squares for centre, half axes, angle and a background that may vary around the vessel.

    A section is accepted when the misfit near the edge is explained by noise
    (standard deviation in HU) and a quarter of the contrast. wall gives the
    assumed brightness (HU) and thickness (mm) of the vessel wall.
    """
    wall_hu, wall_mm = wall

    def model(x: np.ndarray, u: np.ndarray, w: np.ndarray) -> np.ndarray:
        u, w = u - x[0], w - x[1]
        a, b = math.exp(x[2] + x[3]), math.exp(x[2] - x[3])
        d = np.hypot(u, w) + 1e-9
        out = x[5] + (x[6] * u + x[7] * w) / d
        outer = blurred(u, w, a + wall_mm, b + wall_mm, x[4], blur)
        return out + (wall_hu - out) * outer + (blood - wall_hu) * blurred(u, w, a, b, x[4], blur)

    x = np.array([0, 0, math.log(guess), 0, 0, -60.0, 0, 0])
    for turn in range(3):
        near = np.hypot(U - x[0], W - x[1]) < math.exp(x[2]) + 2.8
        u, w, target = U[near], W[near], image[near]
        # Calcium and bone are brighter than blood; they count as blood.
        target = np.minimum(target, blood + 0.15 * (blood - WALL_HU))
        # Shape differences of the two half axes enter weakly so that noise cannot stretch the ellipse.
        def miss(y: np.ndarray) -> np.ndarray:
            return np.concatenate([(model(y, u, w) - target) / 40, [3 * y[3], y[6] / 60, y[7] / 60]])
        low = [-3, -3, math.log(0.4), -0.5, -4, -150, -150, -150]
        high = [3, 3, math.log(7.0), 0.5, 4, 0.5 * (blood + WALL_HU), 150, 150]
        best = optimize.least_squares(miss, np.clip(x, np.array(low) + 1e-6, np.array(high) - 1e-6), bounds=(low, high), loss="soft_l1", x_scale=[1, 1, 0.3, 0.2, 0.5, 60, 60, 60], max_nfev=20, ftol=1e-4, xtol=1e-3)
        done = abs(best.x[2] - x[2]) < 0.02 and turn > 0
        x = best.x
        if done:
            break
    edge = np.abs(np.hypot(U - x[0], W - x[1]) - math.exp(x[2])) < 1.5
    residual = float(np.sqrt(np.mean((model(x, U[edge], W[edge]) - np.minimum(image[edge], blood * 1.15)) ** 2)))
    radius = math.exp(x[2])
    ok = bool(np.hypot(x[0], x[1]) < 2.5 and 0.45 < radius < 6.5 and residual < math.hypot(0.25 * (blood - WALL_HU), 1.2 * noise))
    return Fit(radius, math.exp(-2 * abs(x[3])), (float(x[0]), float(x[1])), residual, ok)


def rays(image: np.ndarray, offset: tuple[float, float] = (0, 0), count: int = 48, reach: float = 6.0) -> tuple[float, float]:
    """Half-height edge in every direction: radius of equal area and the share of directions with an edge."""
    angle = np.arange(count) * 2 * math.pi / count
    r = np.arange(0, reach, 0.1)
    where = [(offset[k] + np.outer(f(angle), r) + HALF) / PIXEL for k, f in enumerate((np.cos, np.sin))]
    lines = ndimage.map_coordinates(image, where, order=1, mode="nearest")
    top = np.median(lines[:, r < 1.0])
    found = np.full(count, np.nan)
    for k, line in enumerate(lines):
        # Walk outwards to the first clear minimum, then take half height.
        fall = np.minimum.accumulate(line)
        rise = np.where(line > fall + 0.2 * (top - fall))[0]
        rise = rise[fall[rise] < top - 0.4 * (top - WALL_HU)]
        end = rise[0] if len(rise) else len(line)
        if end < 2:
            continue
        low = line[:end].min()
        if top - low < 0.5 * (top - WALL_HU):
            continue
        half = 0.5 * (top + low)
        j = np.argmax(line[:end] < half)
        found[k] = r[j - 1] + 0.1 * (line[j - 1] - half) / (line[j - 1] - line[j]) if j else np.nan
    good = np.isfinite(found)
    if not good.any():
        return math.nan, 0.0
    return float(np.sqrt(np.mean(found[good] ** 2))), float(good.mean())


def threshold(image: np.ndarray, blood: float, offset: tuple[float, float] = (0, 0)) -> float:
    """Area above the middle between blood and wall, connected to the centre."""
    label, _ = ndimage.label(image > 0.5 * (blood + WALL_HU))
    centre = tuple(int(round((o + HALF) / PIXEL)) for o in offset)
    return math.sqrt((label == label[centre]).sum() / math.pi) * PIXEL if label[centre] else math.nan


# --------------------------------------------------------------------------
# Whole vessel
# --------------------------------------------------------------------------

def refine(v: Volume, path: np.ndarray, blood: float, blur: Blur, noise: float = 0.0, known: bool = False) -> tuple[np.ndarray, np.ndarray]:
    """Move the path to the middle of its cross-sections: first to the centre of brightness, then to that of the fit.

    known: the path was carried over from another scan and is already close; a
    neighbouring vein of equal brightness must not attract it.
    """
    line, t = resample(path, smooth=0.0 if known else 2.0)
    near = np.hypot(U, W) < 3
    for _ in range(0 if known else 2):
        for k in range(len(line)):
            image = section(v, line[k], t[k])
            weight = np.clip(image[near] - 0.5 * (blood + WALL_HU), 0, 0.5 * (blood - WALL_HU))
            if weight.sum() > 0:
                a, b = frame(t[k])
                line[k] += (U[near] @ weight * a + W[near] @ weight * b) / weight.sum()
        line, t = resample(line)
    for _ in range(2 if known else 1):
        moved, guess = line.copy(), 2.5
        for k in range(len(line)):
            f = fit(section(v, line[k], t[k]), blood, blur.across(t[k]), guess, noise)
            if f.ok:
                a, b = frame(t[k])
                moved[k] = line[k] + f.offset[0] * a + f.offset[1] * b
                guess = f.radius
        line, t = resample(ndimage.median_filter(moved, size=(3, 1), mode="nearest"))
    return line, t


def measure(v: Volume, line: np.ndarray, t: np.ndarray, blood: float, blur: Blur, noise: float = 0.0, wall: tuple[float, float] = (WALL_HU, WALL_MM)) -> list[dict]:
    """The three estimates at every station."""
    rows, guess = [], 2.5
    for k in range(len(line)):
        image = section(v, line[k], t[k])
        f = fit(image, blood, blur.across(t[k]), guess, noise, wall)
        r, share = rays(image, f.offset)
        guess = f.radius if f.ok else guess
        rows.append({"s": float(k), "position": line[k].tolist(), "fit": f.radius, "ratio": f.ratio, "residual": f.residual, "ok": f.ok and share >= 0.6,
                     "rays": r, "share": share, "threshold": threshold(image, blood, f.offset)})
    return rows
