"""R1 research reference: RCR branch with a regulated distal resistance.

The proximal resistance Rp and the compliance C stay constant. The distal
resistance carries two regulating mechanisms acting on its logarithm:

    C x' = (D - x)/Rp - q,          q = x / (Rd exp(m + w))
    tau_m m' = S_m(x) - m,          S_m = A_m tanh(G_m (x/x_ref - 1)/A_m)
    tau_w w' = S_w(q(t - delay)) - w,  S_w = A_w tanh(G_w (q/q_ref - 1)/A_w)

m is a myogenic (pressure) response, w a delayed flow feedback standing for the
tubuloglomerular loop. With G_m = G_w = 0 the model is exactly the RCR branch of
docs/MODEL.md. All values are synthetic; time scales are chosen to fall into
frequency bands reported for rodents. See reports/claude/R1.md.
"""

from __future__ import annotations

import cmath
import math
from dataclasses import dataclass
from typing import Callable

from spec import Bed, ParameterError, _finite_number, _positive

NEWTON_TOLERANCE = 1e-13
NEWTON_LIMIT = 60


@dataclass(frozen=True)
class Regulation:
    """Gains are dimensionless logarithmic slopes at the reference point."""

    gain_m: float = 0.5      # myogenic; negative values describe passive distension
    limit_m: float = 0.7     # largest |ln R| change
    tau_m: float = 2.0       # s; 0 makes resistance an instantaneous function of pressure
    gain_w: float = 1.5      # delayed flow feedback
    limit_w: float = 0.5
    tau_w: float = 8.0       # s
    delay: float = 10.0      # s
    x_ref: float = 72.0      # mmHg, steady state of the symmetric baseline
    q_ref: float = 9.0       # mL/s, same

    def __post_init__(self) -> None:
        for name in ("limit_m", "limit_w", "tau_w", "x_ref", "q_ref"):
            object.__setattr__(self, name, _positive(name, getattr(self, name)))
        for name in ("gain_m", "gain_w", "tau_m", "delay"):
            object.__setattr__(self, name, _finite_number(name, getattr(self, name)))
        if self.gain_w < 0 or self.tau_m < 0 or self.delay < 0:
            raise ParameterError("gain_w, tau_m and delay must not be negative")

    def myogenic(self, x: float) -> tuple[float, float]:
        """Static response S_m and its derivative."""
        z = math.tanh(self.gain_m * (x / self.x_ref - 1) / self.limit_m)
        return self.limit_m * z, self.gain_m / self.x_ref * (1 - z * z)

    def feedback(self, q: float) -> tuple[float, float]:
        z = math.tanh(self.gain_w * (q / self.q_ref - 1) / self.limit_w)
        return self.limit_w * z, self.gain_w / self.q_ref * (1 - z * z)


OFF = Regulation(gain_m=0.0, gain_w=0.0)
DEFAULT = Regulation()


def _count(name: str, value: object, smallest: int = 1) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < smallest:
        raise ParameterError(f"{name} must be an integer of at least {smallest}, got {value!r}")
    return value


# --------------------------------------------------------------------------
# Steady states
# --------------------------------------------------------------------------

def _increasing_root(function: Callable[[float], float], low: float, high: float) -> float:
    """Bisection to the last bit for a function that changes sign once."""
    if function(low) > 0 or function(high) < 0:
        raise ParameterError("root is not bracketed")
    while True:
        middle = 0.5 * (low + high)
        if middle in (low, high):
            return middle
        if function(middle) < 0:
            low = middle
        else:
            high = middle


def outflow(bed: Bed, reg: Regulation, x: float) -> float:
    """Steady flow leaving the compartment at pressure x.

    ln q + S_w(q) = ln(x/Rd) - S_m(x) has one solution because the left side
    increases with q for gain_w >= 0. Logarithms avoid overflow for wide limits.
    """
    target = math.log(x / bed.rd) - reg.myogenic(x)[0]
    if reg.gain_w == 0:
        return math.exp(target)

    def excess(q: float) -> float:
        return math.log(q) + reg.feedback(q)[0] - target
    low = high = reg.q_ref
    while excess(low) > 0:
        low /= 2
    while excess(high) < 0:
        high *= 2
    return _increasing_root(excess, low, high)


def drive_of(bed: Bed, reg: Regulation, x: float) -> float:
    """Closed parametric form of the steady curve: D(x) = x + Rp q(x)."""
    return x + bed.rp * outflow(bed, reg, x)


def steady_range(bed: Bed, reg: Regulation, dp: float) -> tuple[float, float]:
    """Pressures between which every steady state at constant drive dp > 0 lies.

    A steady state has 0 < x < dp and 0 < q < dp/Rp. Both static responses are
    monotone, so there their sum s stays between its end values, and
    x = dp/(1 + (Rp/Rd) exp(-s)) lies between the two values returned. At these
    ends D(x) - dp has opposite signs (or is zero), so one state always exists.
    """
    dp = _positive("dp", dp)
    ends = reg.myogenic(0.0)[0], reg.myogenic(dp)[0]
    flow = reg.feedback(0.0)[0], reg.feedback(dp / bed.rp)[0]

    def pressure(s: float) -> float:
        z = math.log(bed.rp / bed.rd) - s
        return dp * math.exp(-(max(z, 0.0) + math.log1p(math.exp(-abs(z)))))
    low, high = pressure(min(ends) + flow[0]), pressure(max(ends) + flow[1])
    if not low > 0:
        raise ParameterError("steady pressure is too small to represent")
    return low, high


def _extremum(function: Callable[[float], float], low: float, high: float) -> float:
    """Golden-section search for the smallest value of a function with one valley."""
    ratio = (math.sqrt(5) - 1) / 2
    a, b = high - ratio * (high - low), low + ratio * (high - low)
    fa, fb = function(a), function(b)
    for _ in range(48):
        if fa < fb:
            high, b, fb = b, a, fa
            a = high - ratio * (high - low)
            fa = function(a)
        else:
            low, a, fa = a, b, fb
            b = low + ratio * (high - low)
            fb = function(b)
    return a if fa < fb else b


def steady_states(bed: Bed, reg: Regulation, dp: float, samples: int = 4000) -> list[tuple[float, float]]:
    """All steady (x, q) at constant drive; several exist only beyond the fold.

    Scans steady_range() with even steps of ln x. Where D(x) - dp comes close to
    zero without changing sign, the turning point is located, so that two nearby
    states or a tangent one are found too. Turns of the curve narrower than one
    step, which need a very large gain/limit ratio, can still be missed.
    """
    samples = _count("samples", samples, 2)
    low, high = steady_range(bed, reg, dp)
    low, high = low * (1 - 1e-6), high * (1 + 1e-6)  # keeps both end signs clear of rounding

    def excess(x: float) -> float:
        return drive_of(bed, reg, x) - dp
    width = math.log(high / low)
    points = [(x, excess(x)) for x in (low * math.exp(width * i / samples) for i in range(samples + 1))]
    turns = []
    for (a, fa), (_, fb), (c, fc) in zip(points, points[1:], points[2:]):
        if fa * fb > 0 and fb * fc > 0 and abs(fb) <= min(abs(fa), abs(fc)):
            side = 1.0 if fb > 0 else -1.0
            x = _extremum(lambda v: side * excess(v), a, c)
            value = excess(x)
            turns.append((x, 0.0 if abs(value) <= 1e-14 * dp else value))
    points = sorted(points + turns)
    roots = []
    for (a, fa), (b, fb) in zip(points, points[1:]):
        if fa == 0:
            roots.append(a)
        elif fa * fb < 0:
            sign = 1.0 if fb > 0 else -1.0
            roots.append(_increasing_root(lambda x: sign * excess(x), a, b))
    return [(x, outflow(bed, reg, x)) for x in roots]


def steady(bed: Bed, reg: Regulation, dp: float) -> tuple[float, float]:
    states = steady_states(bed, reg, dp)
    if len(states) != 1:
        raise ParameterError(f"{len(states)} steady states at dp = {dp}")
    return states[0]


def local_fold_gain(bed: Bed, reg: Regulation) -> float:
    """Myogenic gain at which the steady curve turns at the reference point.

    d ln q / d ln x = (1 - G_m)/(1 + G_w) there, hence dD/dx > 0 if and only if
    G_m < 1 + (Rd/Rp)(1 + G_w). This is local: other parts of the curve can fold
    at a smaller gain, so it does not guarantee a unique steady state.
    """
    return 1 + bed.rd / bed.rp * (1 + reg.gain_w)


def is_monotone(bed: Bed, reg: Regulation, highest: float = 300.0, samples: int = 3000) -> bool:
    """True if D(x) increases everywhere, i.e. one steady state for every drive."""
    values = [drive_of(bed, reg, highest * (i + 1) / samples) for i in range(samples)]
    return all(b > a for a, b in zip(values, values[1:]))


def fixed_total_flow(beds: dict[str, Bed], reg: Regulation, total: float) -> tuple[float, dict[str, float]]:
    """Steady split when the summed inflow is prescribed: solve for the common drive."""
    def flows(dp: float) -> dict[str, float]:
        return {side: steady(bed, reg, dp)[1] for side, bed in beds.items()}
    low = high = total * 1.0
    while sum(flows(high).values()) < total:
        high *= 1.5
    while sum(flows(low).values()) > total:
        low /= 1.5
    for _ in range(60):
        middle = 0.5 * (low + high)
        if sum(flows(middle).values()) < total:
            low = middle
        else:
            high = middle
    return high, flows(high)


def lambert_w(z: float) -> float:
    """Principal branch for z >= 0 (Newton)."""
    w = math.log1p(z)
    for _ in range(50):
        step = (w * math.exp(w) - z) / (math.exp(w) * (1 + w))
        w -= step
        if abs(step) <= 1e-16 * (1 + abs(w)):
            break
    return w


# --------------------------------------------------------------------------
# Time integration: implicit theta method, theta = 1 is the contract scheme
# --------------------------------------------------------------------------

@dataclass
class Trace:
    """End-of-step values; index 0 is the initial state at t = 0."""

    h: float
    x: list[float]
    qin: list[float]
    qout: list[float]
    m: list[float]
    w: list[float]


def simulate(bed: Bed, reg: Regulation, drive: Callable[[float], float], h: float, steps: int,
             initial: tuple[float, float, float], theta: float = 1.0,
             history: Callable[[float], float] | None = None) -> Trace:
    """March (x, m, w) from t = 0. history(t) supplies outflow for t < 0."""
    h, steps = _positive("h", h), _count("steps", steps)
    if not 0.5 <= theta <= 1:
        raise ParameterError("theta must lie in [0.5, 1]")
    if 0 < reg.delay < h:
        raise ParameterError("a nonzero delay must be at least one step")
    x, m, w = initial
    q = x * math.exp(-(m + w)) / bed.rd
    past = history or (lambda t, q0=q: q0)
    lag = reg.delay / h
    whole = int(math.floor(lag + 1e-9))
    part = lag - whole if lag - whole > 1e-9 else 0.0
    trace = Trace(h, [x], [(drive(0.0) - x) / bed.rp], [q], [m], [w])
    flows = trace.qout

    def delayed(k: int) -> float:
        """Outflow at step k minus the delay, linear between samples."""
        def at(i: int) -> float:
            return flows[i] if i >= 0 else past(i * h)
        i = k - whole
        return at(i) if part == 0.0 else (1 - part) * at(i) + part * at(i - 1)

    am, aw = (h / reg.tau_m if reg.tau_m else math.inf), h / reg.tau_w
    old_lagged = delayed(0) if reg.delay else q
    for k in range(1, steps + 1):
        d0, d1 = drive((k - 1) * h), drive(k * h)
        carry_x = bed.c * x / h + (1 - theta) * ((d0 - x) / bed.rp - q)
        carry_m = m + (1 - theta) * am * (reg.myogenic(x)[0] - m) if reg.tau_m else 0.0
        carry_w = w + (1 - theta) * aw * (reg.feedback(old_lagged)[0] - w)
        scale_m = theta * am / (1 + theta * am) if reg.tau_m else 1.0
        scale_w = theta * aw / (1 + theta * aw)
        base_m = carry_m / (1 + theta * am) if reg.tau_m else 0.0
        base_w = carry_w / (1 + theta * aw)
        lagged = delayed(k) if reg.delay else None
        w1 = base_w + scale_w * reg.feedback(lagged)[0] if lagged is not None else w
        y, flow = x, q
        for _ in range(NEWTON_LIMIT):
            s, ds = reg.myogenic(y)
            m1 = base_m + scale_m * s
            open_flow = y * math.exp(-m1) / bed.rd
            relative = 1 / y - scale_m * ds
            if lagged is None:  # feedback without delay: solve q = open_flow exp(-w1(q))
                for _ in range(NEWTON_LIMIT):
                    f, df = reg.feedback(flow)
                    w1 = base_w + scale_w * f
                    step = (flow - open_flow * math.exp(-w1)) / (1 + flow * scale_w * df)
                    flow -= step
                    if abs(step) <= NEWTON_TOLERANCE * abs(flow):
                        break
                slope = flow * relative / (1 + flow * scale_w * reg.feedback(flow)[1])
            else:
                flow = open_flow * math.exp(-w1)
                slope = flow * relative
            residual = bed.c * y / h - carry_x - theta * ((d1 - y) / bed.rp - flow)
            step = residual / (bed.c / h + theta * (1 / bed.rp + slope))
            y -= step
            if not y > 0:
                raise ArithmeticError("compartment pressure left the model domain")
            if abs(step) <= NEWTON_TOLERANCE * abs(y):
                break
        else:
            raise ArithmeticError(f"Newton iteration did not converge at step {k}")
        x = y
        m = base_m + scale_m * reg.myogenic(x)[0]
        if lagged is None:
            w = base_w + scale_w * reg.feedback(flow)[0]
            old_lagged = flow
        else:
            w, old_lagged = w1, lagged
        q = x * math.exp(-(m + w)) / bed.rd
        trace.x.append(x)
        trace.qin.append((d1 - x) / bed.rp)
        flows.append(q)
        trace.m.append(m)
        trace.w.append(w)
    return trace


def rk4(bed: Bed, reg: Regulation, drive: Callable[[float], float], h: float, steps: int,
        initial: tuple[float, float, float]) -> list[tuple[float, float]]:
    """Independent explicit fourth-order solver; (x, qout) at every step.

    Delayed values use cubic Hermite interpolation of flow and its derivative.
    Shares only the right-hand side definition with simulate(); needs tau_m > 0.
    """
    h, steps = _positive("h", h), _count("steps", steps)
    if reg.tau_m <= 0 or 0 < reg.delay < h:
        raise ParameterError("rk4 needs tau_m > 0 and a delay of zero or at least one step")
    flow: list[float] = []
    slope: list[float] = []

    def lagged(t: float) -> float:
        s = t / h
        if s <= 0:
            return flow[0]
        i = min(int(s), len(flow) - 2)
        u = s - i
        a, b, c, d = flow[i], flow[i + 1], h * slope[i], h * slope[i + 1]
        return (1 + 2 * u) * (1 - u) ** 2 * a + u * (1 - u) ** 2 * c + u * u * (3 - 2 * u) * b + u * u * (u - 1) * d

    def rate(t: float, y: tuple[float, float, float]) -> tuple[float, float, float]:
        x, m, w = y
        q = x * math.exp(-m - w) / bed.rd
        sensed = q if reg.delay == 0 else lagged(t - reg.delay)
        return (((drive(t) - x) / bed.rp - q) / bed.c, (reg.myogenic(x)[0] - m) / reg.tau_m,
                (reg.feedback(sensed)[0] - w) / reg.tau_w)

    def push(t: float, y: tuple[float, float, float]) -> None:
        x, m, w = y
        q = x * math.exp(-m - w) / bed.rd
        flow.append(q)
        slope.append(0.0)
        dx, dm, dw = rate(t, y)
        slope[-1] = q * (dx / x - dm - dw)

    y, out = initial, []
    push(0.0, y)
    out.append((y[0], flow[0]))
    for k in range(steps):
        t = k * h
        k1 = rate(t, y)
        k2 = rate(t + h / 2, tuple(a + h / 2 * b for a, b in zip(y, k1)))
        k3 = rate(t + h / 2, tuple(a + h / 2 * b for a, b in zip(y, k2)))
        k4 = rate(t + h, tuple(a + h * b for a, b in zip(y, k3)))
        y = tuple(a + h * (p + 2 * q + 2 * r + s) / 6 for a, p, q, r, s in zip(y, k1, k2, k3, k4))
        push(t + h, y)
        out.append((y[0], flow[-1]))
    return out


# --------------------------------------------------------------------------
# Linear stability of a steady state
# --------------------------------------------------------------------------

def characteristic(bed: Bed, reg: Regulation, x: float, q: float) -> Callable[[complex], complex]:
    """chi(s) whose zeros are the growth rates of small perturbations.

    chi = (C s + 1/Rp)(1 + q K_w) + q/x - q K_m, with
    K_m = S_m'/(1 + tau_m s), K_w = S_w' exp(-s delay)/(1 + tau_w s).
    """
    dm, dw = reg.myogenic(x)[1], reg.feedback(q)[1]

    def chi(s: complex) -> complex:
        km = dm / (1 + reg.tau_m * s)
        kw = dw * cmath.exp(-s * reg.delay) / (1 + reg.tau_w * s)
        return (bed.c * s + 1 / bed.rp) * (1 + q * kw) + q / x - q * km
    return chi


def unstable_roots(bed: Bed, reg: Regulation, x: float, q: float) -> int:
    """Number of growth rates with positive real part (argument principle).

    chi has no poles for Re s >= 0. Outside the radius used here C s dominates,
    so a half disc encloses every unstable root. Segments are halved until a bound
    on |chi'| shows that chi cannot turn by more than about half a radian; sampling
    by the observed turn alone would miss full rotations of exp(-s delay).
    """
    chi = characteristic(bed, reg, x, q)
    dm, dw = abs(reg.myogenic(x)[1]), reg.feedback(q)[1]
    radius = 2 * max(2 * q * dw / reg.tau_w, 2 * ((1 + q * dw) / bed.rp + q / x + q * dm) / bed.c)

    def steepest(low: float, high: float) -> float:
        """Upper bound of |chi'| for low <= |s| <= high and Re s >= 0."""
        kw, km = 1 / math.hypot(1, reg.tau_w * low), 1 / math.hypot(1, reg.tau_m * low)
        return (bed.c * (1 + q * dw) + (bed.c * high + 1 / bed.rp) * q * dw * kw * (reg.delay + reg.tau_w * kw)
                + q * dm * reg.tau_m * km * km)

    def on_axis(u: float) -> complex:
        return complex(0, radius * (1 - 2 * u))

    def on_arc(u: float) -> complex:
        return radius * cmath.exp(1j * math.pi * (u - 0.5))

    total = 0.0
    for leg, length in ((on_axis, 2 * radius), (on_arc, math.pi * radius)):
        stack = [(0.0, 0.5, chi(leg(0.0)), chi(leg(0.5))), (0.5, 1.0, chi(leg(0.5)), chi(leg(1.0)))]
        while stack:
            a, b, fa, fb = stack.pop()
            ends = sorted((abs(leg(a)), abs(leg(b))))
            if (b - a) * length * steepest(*ends) > 0.5 * min(abs(fa), abs(fb)):
                if b - a < 1e-13:
                    raise ArithmeticError("a root lies on the stability boundary")
                c = 0.5 * (a + b)
                fc = chi(leg(c))
                stack += [(a, c, fa, fc), (c, b, fc, fb)]
            else:
                total += cmath.phase(fb / fa)
    return round(total / (2 * math.pi))


def refine_root(chi: Callable[[complex], complex], guess: complex) -> complex:
    s = guess
    for _ in range(100):
        d = 1e-6 * (1 + abs(s))
        step = chi(s) * 2 * d / (chi(s + d) - chi(s - d))
        s -= step
        if abs(step) < 1e-14 * (1 + abs(s)):
            break
    return s


def hopf_point(bed: Bed, reg: Regulation, highest: float = 3.0, samples: int = 60000) -> tuple[float, float]:
    """Smallest feedback gain with a purely imaginary root at the reference state.

    chi is linear in G_w there: G_w(w) = -P(iw)(1 + iw tau_w) exp(iw delay)/(iw C + 1/Rp)
    must be real and positive. Returns (critical gain, angular frequency).
    """
    x, q = reg.x_ref, reg.q_ref

    def gain(omega: float) -> complex:
        s = 1j * omega
        p = bed.c * s + 1 / bed.rp + q / x - q * reg.gain_m / x / (1 + reg.tau_m * s)
        return -p * (1 + reg.tau_w * s) * cmath.exp(s * reg.delay) / (bed.c * s + 1 / bed.rp)

    best = (math.inf, math.nan)
    grid = [highest * (i + 1) / samples for i in range(samples)]
    previous = gain(grid[0])
    for a, b in zip(grid, grid[1:]):
        current = gain(b)
        if previous.imag * current.imag <= 0:
            sign = 1.0 if current.imag > previous.imag else -1.0
            omega = _increasing_root(lambda v: sign * gain(v).imag, a, b)
            value = gain(omega).real
            if 0 < value < best[0]:
                best = (value, omega)
        previous = current
    return best
