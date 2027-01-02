"""R2: Bayesian estimation of Rp, Rd and C from synthetic periodic waveforms.

theta = (ln Rp, ln Rd, ln C) has an independent normal prior. Inference uses

    phi = (ln R, ln tau, ln(Rp/Rd)),   R = Rp + Rd,   tau = C Rp Rd / R.

The map theta -> phi is one-to-one and preserves volume, so densities carry over
without a factor. Outflow depends on (R, tau) only: beds with equal outflow form
straight lines along the third axis. For a drive with one harmonic, sampled over
whole cycles with independent normal noise, mean, first harmonic and residual sum
of squares are sufficient, so a likelihood costs a few operations.

Two methods that share only the density are provided: importance sampling from a
multivariate t around the mode, and a tensor trapezoid rule. All data and priors
are synthetic. See reports/claude/R2.md.
"""

from __future__ import annotations

import math
import random
from bisect import bisect_right
from dataclasses import dataclass
from typing import Callable, Sequence

from spec import DRIVE, Bed, ParameterError

Vector = Sequence[float]


def _need(condition: bool, message: str) -> None:
    if not condition:
        raise ParameterError(message)


def _whole(value: object, least: int) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= least


SIGNALS = ("qin", "qout", "pc")
SIGMA = {"qin": 0.1, "qout": 0.1, "pc": 1.0}  # assumed noise per sample: mL/s, mL/s, mmHg
OMEGA = DRIVE.omega


@dataclass(frozen=True)
class Prior:
    """Independent normal densities of ln Rp, ln Rd and ln C."""

    mean: tuple[float, float, float] = (math.log(3.0), math.log(8.0), math.log(0.12))
    sd: tuple[float, float, float] = (0.5, 0.4, 0.5)

    def __post_init__(self) -> None:
        _need(len(self.mean) == len(self.sd) == 3 and all(map(math.isfinite, self.mean)), "the prior needs three finite means")
        _need(all(math.isfinite(s) and s > 0 for s in self.sd), "prior widths must be finite and positive")

    def draw(self, rng: random.Random) -> tuple[float, ...]:
        return tuple(rng.gauss(m, s) for m, s in zip(self.mean, self.sd))


PRIOR = Prior()
FLAT = Prior(sd=(1e6, 1e6, 1e6))


# --------------------------------------------------------------------------
# Coordinates and forward model
# --------------------------------------------------------------------------

def to_phi(theta: Vector) -> tuple[float, float, float]:
    u = theta[0] - theta[1]
    log_r = theta[1] + _log1pexp(u)
    return log_r, theta[2] + theta[0] + theta[1] - log_r, u


def to_theta(phi: Vector) -> tuple[float, float, float]:
    log_r, log_tau, u = phi[0], phi[1], phi[2]
    s = _log1pexp(u)
    return log_r + u - s, log_r - s, log_tau - log_r + 2 * s - u


def _log1pexp(u: float) -> float:
    return max(u, 0.0) + math.log1p(math.exp(-abs(u)))


def theta_of(bed: Bed) -> tuple[float, float, float]:
    return math.log(bed.rp), math.log(bed.rd), math.log(bed.c)


def rate(steps: int | None = None, period: float = DRIVE.period) -> complex:
    """i omega for the exact model; its backward-Euler counterpart for a finite step."""
    omega = 2 * math.pi / period
    if steps is None:
        return complex(0.0, omega)
    h = period / steps
    return (1 - complex(math.cos(omega * h), -math.sin(omega * h))) / h


def gains(phi: Vector, signal: str, s: complex) -> tuple[float, complex]:
    """Response to the mean and to the harmonic of Pa - Pv. pc means Pc - Pv."""
    resistance, st = math.exp(phi[0]), s * math.exp(phi[1])
    if signal == "qout":
        return 1 / resistance, 1 / (resistance * (1 + st))
    if signal == "qin":  # C Rd s = s tau (R/Rp)
        return 1 / resistance, (1 + st * (1 + math.exp(-phi[2]))) / (resistance * (1 + st))
    if signal == "pc":
        part = 1 / (1 + math.exp(phi[2]))
        return part, part / (1 + st)
    raise ParameterError(f"unknown signal {signal!r}")


# --------------------------------------------------------------------------
# Data
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class Observation:
    """Sufficient statistics of one waveform: y = mean + Re(h) sin + Im(h) cos + residual."""

    signal: str
    count: int
    mean: float
    harmonic: complex
    rss: float
    sigma: float
    drive_mean: float = DRIVE.mean
    drive_amplitude: float = DRIVE.amplitude
    lag: float = 0.0  # correlation of neighbouring residuals

    def __post_init__(self) -> None:
        _need(self.signal in SIGNALS, f"unknown signal {self.signal!r}")
        _need(_whole(self.count, 4), "at least four samples are needed for a mean, a harmonic and a residual")
        _need(math.isfinite(self.sigma) and self.sigma > 0, "the noise must be finite and positive")
        _need(all(map(math.isfinite, (self.mean, self.harmonic.real, self.harmonic.imag, self.drive_mean, self.drive_amplitude, self.lag))), "statistics must be finite")
        _need(math.isfinite(self.rss) and self.rss >= 0, "the residual sum of squares must be finite and not negative")

    def squares(self, mean: float, harmonic: complex) -> float:
        """Sum of squared deviations of the samples from a given model waveform."""
        d = self.harmonic - harmonic
        return self.rss + self.count * ((self.mean - mean) ** 2 + 0.5 * (d.real * d.real + d.imag * d.imag))


def reduce_samples(signal: str, samples: Vector, steps: int, sigma: float, **drive: float) -> Observation:
    """Least-squares mean and harmonic of samples at t = h, 2h, ... over whole cycles."""
    n = len(samples)
    if not _whole(steps, 4) or n == 0 or n % steps:
        raise ParameterError("samples must cover whole cycles of at least four steps")
    _need(all(map(math.isfinite, samples)), "samples must be finite")
    angles = [2 * math.pi * k / steps for k in range(1, steps + 1)]
    sine, cosine = [math.sin(a) for a in angles], [math.cos(a) for a in angles]
    mean = math.fsum(samples) / n
    a = 2 * math.fsum(y * sine[k % steps] for k, y in enumerate(samples)) / n
    b = 2 * math.fsum(y * cosine[k % steps] for k, y in enumerate(samples)) / n
    rest = [y - mean - a * sine[k % steps] - b * cosine[k % steps] for k, y in enumerate(samples)]
    rss = math.fsum(r * r for r in rest)
    lag = math.fsum(p * q for p, q in zip(rest, rest[1:])) / rss if rss else 0.0
    return Observation(signal, n, mean, complex(a, b), rss, sigma, lag=lag, **drive)


def waveform(theta: Vector, signal: str, steps: int, s: complex | None = None, mean: float = DRIVE.mean, amplitude: float = DRIVE.amplitude) -> list[float]:
    g0, g1 = gains(to_phi(theta), signal, rate() if s is None else s)
    angles = [2 * math.pi * k / steps for k in range(1, steps + 1)]
    return [mean * g0 + amplitude * (g1.real * math.sin(a) + g1.imag * math.cos(a)) for a in angles]


def synthesize(theta: Vector, signals: Sequence[str], rng: random.Random, *, cycles: int = 1, steps: int = 240, noise: dict | None = None,
               assumed: dict | None = None, correlation: float = 0.0, drive_gain: float = 1.0) -> tuple[Observation, ...]:
    """Noisy samples in the time domain, then reduced. assumed is what the analyst believes."""
    noise = noise or SIGMA
    result = []
    for signal in signals:
        clean, sigma, e = waveform(theta, signal, steps), noise[signal], rng.gauss(0.0, 1.0)
        fresh, samples = math.sqrt(1 - correlation * correlation), []
        for k in range(cycles * steps):
            samples.append(drive_gain * clean[k % steps] + sigma * e)
            e = correlation * e + fresh * rng.gauss(0.0, 1.0)
        result.append(reduce_samples(signal, samples, steps, (assumed or noise)[signal]))
    return tuple(result)


def expected(theta: Vector, signals: Sequence[str], cycles: float = 1, steps: int = 240, noise: dict | None = None) -> tuple[Observation, ...]:
    """Noise-free statistics with the residual a correct model leaves on average."""
    _need(_whole(steps, 4) and math.isfinite(cycles) and cycles > 0, "at least four steps and a positive number of cycles are needed")
    result = []
    for signal in signals:
        g0, g1 = gains(to_phi(theta), signal, rate())
        sigma, n = (noise or SIGMA)[signal], int(cycles * steps)
        result.append(Observation(signal, n, DRIVE.mean * g0, DRIVE.amplitude * g1, (n - 3) * sigma * sigma, sigma))
    return tuple(result)


# --------------------------------------------------------------------------
# Posterior density
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class Problem:
    """Unnormalised posterior in v = (phi, ln g).

    ln g, the logarithm of an unknown scale error of the pressure sensor, is
    present only if gain_sd > 0. noise is "known" (each sigma is right) or
    "estimated" (sigma integrated out with density 1/sigma for every signal).
    inflation > 1 discounts the data for serially correlated noise.
    """

    data: tuple[Observation, ...]
    prior: Prior = PRIOR
    noise: str = "known"
    gain_sd: float = 0.0
    inflation: float = 1.0
    s: complex = complex(0.0, OMEGA)

    def __post_init__(self) -> None:
        if self.noise not in ("known", "estimated") or not 0 <= self.gain_sd < math.inf or not 1 <= self.inflation < math.inf:
            raise ParameterError("invalid noise model")
        if self.noise == "estimated":
            for o in self.data:  # rounding alone leaves about 1e-16 of the signal per sample
                size = max(abs(o.mean), abs(o.harmonic))
                _need(o.rss > o.count * (1e-12 * size) ** 2, f"{o.signal} fits without residual, so its noise cannot be estimated; give it as known")

    @property
    def dimension(self) -> int:
        return 4 if self.gain_sd else 3

    def scale(self, o: Observation) -> float:
        """Noise variance used to locate and scale the proposal."""
        return self.inflation * (o.sigma ** 2 if self.noise == "known" else o.rss / (o.count - 3))

    def log_density(self, v: Vector) -> float:
        theta, value = to_theta(v), 0.0
        for t, m, d in zip(theta, self.prior.mean, self.prior.sd):
            z = (t - m) / d
            value -= 0.5 * z * z
        g = 1.0
        if self.gain_sd:
            value -= 0.5 * (v[3] / self.gain_sd) ** 2
            g = math.exp(v[3])
        for o in self.data:
            g0, g1 = gains(v, o.signal, self.s)
            squares = o.squares(g * o.drive_mean * g0, g * o.drive_amplitude * g1)
            if self.noise == "known":
                value -= 0.5 * squares / (o.sigma * o.sigma * self.inflation)
            else:
                value -= 0.5 * o.count / self.inflation * math.log(squares)
        return value

    def residuals(self, v: Vector) -> list[float]:
        """Whitened residuals; half their sum of squares is -log_density + constant (known noise)."""
        r = [(t - m) / d for t, m, d in zip(to_theta(v), self.prior.mean, self.prior.sd)]
        g = 1.0
        if self.gain_sd:
            r.append(v[3] / self.gain_sd)
            g = math.exp(v[3])
        for o in self.data:
            g0, g1 = gains(v, o.signal, self.s)
            w = math.sqrt(o.count / self.scale(o))
            d = o.harmonic - g * o.drive_amplitude * g1
            r += [w * (o.mean - g * o.drive_mean * g0), w * d.real / math.sqrt(2), w * d.imag / math.sqrt(2)]
        return r


# --------------------------------------------------------------------------
# Mode and local covariance
# --------------------------------------------------------------------------

def cholesky(a: Sequence[Vector]) -> list[list[float]]:
    n = len(a)
    low = [[0.0] * n for _ in range(n)]
    for i in range(n):
        for j in range(i + 1):
            value = a[i][j] - math.fsum(low[i][k] * low[j][k] for k in range(j))
            if i == j:
                if not value > 0:
                    raise ArithmeticError("matrix is not positive definite")
                low[i][i] = math.sqrt(value)
            else:
                low[i][j] = value / low[j][j]
    return low


def solve(low: Sequence[Vector], b: Vector) -> list[float]:
    """Solution of L L^T x = b."""
    n, y = len(b), []
    for i in range(n):
        y.append((b[i] - math.fsum(low[i][k] * y[k] for k in range(i))) / low[i][i])
    x = [0.0] * n
    for i in reversed(range(n)):
        x[i] = (y[i] - math.fsum(low[k][i] * x[k] for k in range(i + 1, n))) / low[i][i]
    return x


def inverse(a: Sequence[Vector]) -> list[list[float]]:
    low, n = cholesky(a), len(a)
    columns = [solve(low, [float(i == j) for i in range(n)]) for j in range(n)]
    return [[0.5 * (columns[i][j] + columns[j][i]) for j in range(n)] for i in range(n)]


def _normal_equations(p: Problem, v: Vector) -> tuple[float, list[float], list[list[float]]]:
    r, step, columns = p.residuals(v), 1e-5, []
    for i in range(len(v)):
        up, down = list(v), list(v)
        up[i] += step
        down[i] -= step
        columns.append([(a - b) / (2 * step) for a, b in zip(p.residuals(up), p.residuals(down))])
    gradient = [math.fsum(a * b for a, b in zip(c, r)) for c in columns]
    hessian = [[math.fsum(a * b for a, b in zip(c, d)) for d in columns] for c in columns]
    # Along ln(Rp/Rd) the data may be silent, and then the curvature of theta(phi)
    # in the prior is not small compared with the Gauss-Newton term. It is
    # theta'' = q (-1, -1, 2) with q = Rp Rd / R^2.
    q = 1 / (2 + 2 * math.cosh(v[2])) if abs(v[2]) < 700 else 0.0
    full = [row[:] for row in hessian]
    full[2][2] += q * math.fsum(w * z / d for w, z, d in zip((-1, -1, 2), r, p.prior.sd))
    try:
        cholesky(full)
    except ArithmeticError:
        full = hessian
    return math.fsum(x * x for x in r), gradient, full


def mode(p: Problem, start: Vector | None = None) -> tuple[list[float], list[list[float]]]:
    """Levenberg-Marquardt minimum of the whitened residuals and its covariance."""
    v = list(start) if start else [*to_phi(p.prior.mean), *([0.0] if p.gain_sd else [])]
    damping, (cost, gradient, hessian) = 1e-3, _normal_equations(p, v)
    for _ in range(200):
        damped = [[h * (1 + damping * (i == j)) for j, h in enumerate(row)] for i, row in enumerate(hessian)]
        move = solve(cholesky(damped), [-g for g in gradient])
        largest = max(abs(m) for m in move)
        trial = [a + m * min(1.0, 2.0 / largest) for a, m in zip(v, move)] if largest else v
        new = math.fsum(x * x for x in p.residuals(trial))
        if new <= cost:
            done = largest < 1e-9 or cost - new <= 1e-13 * (1 + cost) and largest < 1e-6
            v, damping = trial, max(damping / 10, 1e-12)
            cost, gradient, hessian = _normal_equations(p, v)
            if done:
                break
        else:
            damping *= 10
            if damping > 1e12:
                break
    if math.fsum(g * m for g, m in zip(gradient, solve(cholesky(hessian), gradient))) > 1e-6 * (1 + cost):
        raise ArithmeticError("mode search did not converge")
    return v, inverse(hessian)


# --------------------------------------------------------------------------
# Method 1: importance sampling
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class Weighted:
    """Weighted posterior draws; weights sum to one."""

    draws: list[tuple[float, ...]]
    weights: list[float]

    @property
    def effective(self) -> float:
        return 1 / math.fsum(w * w for w in self.weights)

    def moments(self, f: Callable[[Vector], float]) -> tuple[float, float]:
        values = [f(v) for v in self.draws]
        mean = math.fsum(w * x for w, x in zip(self.weights, values))
        return mean, math.sqrt(math.fsum(w * (x - mean) ** 2 for w, x in zip(self.weights, values)))

    def below(self, f: Callable[[Vector], float], value: float) -> float:
        """Posterior probability of f(v) <= value."""
        return math.fsum(w for v, w in zip(self.draws, self.weights) if f(v) <= value)

    def resample(self, count: int) -> list[tuple[float, ...]]:
        """Equally weighted draws by systematic selection."""
        chosen, total, i = [], self.weights[0], 0
        for k in range(count):
            while total < (k + 0.5) / count and i < len(self.weights) - 1:
                i += 1
                total += self.weights[i]
            chosen.append(self.draws[i])
        return chosen

    def quantiles(self, f: Callable[[Vector], float], levels: Vector) -> list[float]:
        _need(all(0 <= p <= 1 for p in levels), "quantile levels must lie between 0 and 1")
        pairs = sorted((f(v), w) for v, w in zip(self.draws, self.weights))
        total, cumulative = 0.0, []
        for _, w in pairs:
            total += w
            cumulative.append(total)
        return [pairs[min(bisect_right(cumulative, p * total), len(pairs) - 1)][0] for p in levels]


def importance(p: Problem, count: int, rng: random.Random, freedom: float = 6.0, widen: float = 1.1) -> Weighted:
    centre, covariance = mode(p)
    low, d = cholesky(covariance), len(centre)
    draws, logs = [], []
    for _ in range(count):
        z = [rng.gauss(0.0, 1.0) for _ in range(d)]
        stretch = widen * math.sqrt(freedom / (2 * rng.gammavariate(freedom / 2, 1.0)))
        z = [stretch * x for x in z]
        v = tuple(c + sum(low[i][k] * z[k] for k in range(i + 1)) for i, c in enumerate(centre))
        square = sum(x * x for x in z) / (widen * widen)
        draws.append(v)
        logs.append(p.log_density(v) + 0.5 * (freedom + d) * math.log1p(square / freedom))
    top = max(logs)
    weights = [math.exp(x - top) for x in logs]
    total = math.fsum(weights)
    return Weighted(draws, [w / total for w in weights])


# --------------------------------------------------------------------------
# Method 2: tensor trapezoid rule (exponentially accurate for such densities)
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class Marginal:
    """Density of one coordinate on an even grid."""

    points: list[float]
    mass: list[float]

    def moments(self) -> tuple[float, float]:
        mean = math.fsum(m * x for m, x in zip(self.mass, self.points))
        return mean, math.sqrt(math.fsum(m * (x - mean) ** 2 for m, x in zip(self.mass, self.points)))

    def below(self, value: float) -> float:
        total, step = 0.0, self.points[1] - self.points[0]
        for x, m in zip(self.points, self.mass):  # each mass is spread over its own cell
            total += m * min(1.0, max(0.0, (value - x) / step + 0.5))
        return total


def quadrature(p: Problem, axis: int, coordinates: str = "phi", fine: float = 0.1, coarse: float = 0.5, reach: float = 7.0) -> Marginal:
    """Marginal of one phi or theta coordinate, integrating over all others."""
    centre, covariance = mode(p)
    d = len(centre)
    if coordinates == "theta":
        jacobian = _slope(to_theta, centre)
        jacobian = [[jacobian[i][j] if i < 3 and j < 3 else float(i == j) for j in range(d)] for i in range(d)]
        covariance = [[math.fsum(jacobian[i][k] * covariance[k][m] * jacobian[j][m] for k in range(d) for m in range(d)) for j in range(d)] for i in range(d)]
        centre = [*to_theta(centre), *centre[3:]]
        density = lambda v: p.log_density((*to_phi(v), *v[3:]))
    else:
        density = p.log_density
    order = [axis] + [i for i in range(d) if i != axis]  # so that the first factor moves the chosen axis alone
    low = cholesky([[covariance[i][j] for j in order] for i in order])
    ticks = lambda h: [h * k for k in range(-round(reach / h), round(reach / h) + 1)]
    inner = [[]]
    for _ in range(d - 1):
        inner = [[*z, t] for z in inner for t in ticks(coarse)]
    peak, points, mass = density(centre), [], []
    for first in ticks(fine):
        total = 0.0
        for rest in inner:
            z, v = [first, *rest], [0.0] * d
            for i, target in enumerate(order):
                v[target] = centre[target] + sum(low[i][k] * z[k] for k in range(i + 1))
            total += math.exp(density(v) - peak)
        points.append(centre[axis] + low[0][0] * first)
        mass.append(total)
    whole = math.fsum(mass)
    return Marginal(points, [m / whole for m in mass])


def _slope(f: Callable[[Vector], Vector], v: Vector, step: float = 1e-6) -> list[list[float]]:
    columns = []
    for j in range(3):
        up, down = list(v), list(v)
        up[j] += step
        down[j] -= step
        columns.append([(a - b) / (2 * step) for a, b in zip(f(up), f(down))])
    return [list(row) for row in zip(*columns)]
