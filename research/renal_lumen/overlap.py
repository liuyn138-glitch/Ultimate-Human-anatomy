"""Cross-sectional overlap of two simple polygons with transverse crossings only."""
from fractions import Fraction
from math import fsum
import numpy as np

from .rings import polygon, simple, cross2
from .surfaces import require


def _det(a, b):
    return a[0] * b[1] - a[1] * b[0]


def _diff(a, b):
    return a[0] - b[0], a[1] - b[1]


def _mix(p, d, t):
    return p[0] + d[0] * t, p[1] + d[1] * t


def _edges(x):
    return list(zip(x, x[1:] + x[:1], strict=True))


def _internal(p, ring):
    """Exact odd/even test on binary64 inputs lifted to rational numbers."""
    inside = False
    for a, b in _edges(ring):
        turn = _det(_diff(b, a), _diff(p, a))
        if turn == 0 and all(min(a[i], b[i]) <= p[i] <= max(a[i], b[i]) for i in (0, 1)):
            raise ValueError("ambiguous boundary contact")
        if (a[1] > p[1]) != (b[1] > p[1]) and (turn > 0) == (b[1] > a[1]):
            inside = not inside
    return inside


def exact_intersection(left, right):
    """Return area, proper crossings and oriented loops. Reject ambiguous endpoint contacts."""
    for xy in (left, right):
        simple(xy)
        require(polygon(xy)[0] > 0, "positive orientation required")
    a, b = [[tuple(Fraction(float(x)) for x in p) for p in xy] for xy in (left, right)]
    cuts = [[{0, 1} for _ in v] for v in (a, b)]
    crossings = []
    for i, (p, q) in enumerate(_edges(a)):
        d = _diff(q, p)
        for j, (u, v) in enumerate(_edges(b)):
            if any(max(p[k], q[k]) < min(u[k], v[k]) or max(u[k], v[k]) < min(p[k], q[k])
                   for k in (0, 1)):
                continue
            h, m = _diff(v, u), _diff(u, p)
            den = _det(d, h)
            if not den:
                require(_det(m, d) != 0, "ambiguous collinear boundaries")
                continue
            t, w = _det(m, h) / den, _det(m, d) / den
            if 0 <= t <= 1 and 0 <= w <= 1:
                require(0 < t < 1 and 0 < w < 1, "ambiguous endpoint contact")
                cuts[0][i].add(t)
                cuts[1][j].add(w)
                crossings.append(_mix(p, d, t))
    links = {}
    twice = Fraction(0)
    for ring, other, split in ((a, b, cuts[0]), (b, a, cuts[1])):
        for (p, q), steps in zip(_edges(ring), split, strict=True):
            d = _diff(q, p)
            times = sorted(steps)
            for start, end in zip(times[:-1], times[1:], strict=True):
                mid = _mix(p, d, (start + end) * Fraction(1, 2))
                if _internal(mid, other):
                    x, y = _mix(p, d, start), _mix(p, d, end)
                    require(x not in links, "multiple successors")
                    links[x] = y
                    twice += _det(x, y)
    require(set(links) == set(links.values()) and twice >= 0, "open overlap boundary")
    loops = []
    while links:
        start = min(links)
        v, loop = start, []
        while True:
            loop.append(list(map(float, v)))
            v = links.pop(v)
            if v == start:
                break
        require(len(loop) > 2, "empty boundary")
        loops.append(loop)
    return dict(area_mm2=float(twice / 2), crossings_mm=[list(map(float, c)) for c in crossings],
                overlap_mm=loops)


def _convex_area(source, clip):
    """Floating-point half-plane clipping of one positive triangle against another."""
    p = source
    for a, b in zip(clip, np.roll(clip, -1, axis=0), strict=True):
        if len(p) < 3:
            return 0.
        out = []
        h = cross2(b - a, p - a)
        for i in range(len(p)):
            if (h[i] >= 0) != (h[i-1] >= 0):
                t = h[i-1] / (h[i-1] - h[i])
                out.append(p[i-1] + t * (p[i] - p[i-1]))
            if h[i] >= 0:
                out.append(p[i])
        p = np.asarray(out)
    if len(p) < 3:
        return 0.
    p -= p[0].copy()
    return float(cross2(p, np.roll(p, -1, axis=0)).sum() / 2)


def fan_intersection(left, right):
    """Separate numerical route for rings star-shaped about their area centroids."""
    def fan(ring):
        simple(ring)
        _, c = polygon(ring)
        nxt = np.roll(ring, -1, axis=0)
        require((cross2(ring - c, nxt - c) > 0).all(), "no positive triangle fan")
        return [np.array([c, a, b]) for a, b in zip(ring, nxt, strict=True)]
    p, q = fan(left), fan(right)
    return fsum(_convex_area(t, u) for t in p for u in q)
