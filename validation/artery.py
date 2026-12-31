"""R3: one elastic artery (1D) ending in the RCR bed of the contract (0D).

    A_t + Q_x = 0
    Q_t + (alpha Q^2/A)_x + (A/rho) p_x = -K Q/A,     K = 2 (zeta + 2) pi mu/rho
    p = p_ref + beta (sqrt(A/A_ref) - 1)
    outlet:  p - Pc = R1 Q,   C Pc' = Q - (Pc - Pout)/R2

zeta is the exponent of the assumed velocity profile. All quantities are SI.

solve() is a finite-volume scheme, second order in space and time. The outlet
flow that leaves the last cell is the very number that enters the Windkessel, so
volume is conserved across the 1D-0D interface to rounding error.

line_response() is an independent reference: the exact solution of the equations
linearised about rest, written with transmission-line theory. It shares no code
with the scheme. See reports/claude/R3.md. Needs NumPy.
"""

from __future__ import annotations

import cmath
import math
from dataclasses import dataclass, replace
from typing import Callable

import numpy as np

from spec import Bed, ParameterError, _finite_number, _positive

MMHG = 133.322387415  # Pa
ML = 1e-6             # m^3
RESISTANCE = MMHG / ML  # Pa s/m^3 per mmHg s/mL
COMPLIANCE = ML / MMHG  # m^3/Pa per mL/mmHg


@dataclass(frozen=True)
class Artery:
    """Uniform vessel; beta is the pressure that would double the radius."""

    length: float
    area: float               # at reference pressure
    beta: float
    p_ref: float = 0.0
    rho: float = 1060.0
    mu: float = 4.0e-3
    zeta: float = 2.0
    alpha: float = 1.0

    def __post_init__(self) -> None:
        for name in ("length", "area", "beta", "rho"):
            object.__setattr__(self, name, _positive(name, getattr(self, name)))
        for name in ("p_ref", "mu", "zeta", "alpha"):
            object.__setattr__(self, name, _finite_number(name, getattr(self, name)))
        if self.mu < 0 or self.zeta < 0 or not 1 <= self.alpha <= 4 / 3 + 1e-12:
            raise ParameterError("mu and zeta must not be negative and alpha must lie in [1, 4/3]")

    @classmethod
    def from_wall(cls, length: float, radius: float, thickness: float, modulus: float, **other: float) -> "Artery":
        """Thin linear elastic wall with Poisson ratio 1/2: beta = (4/3) E h/r."""
        return cls(length, math.pi * radius ** 2, 4 / 3 * modulus * thickness / radius, **other)

    @property
    def friction(self) -> float:
        return 2 * (self.zeta + 2) * math.pi * self.mu / self.rho

    def pressure(self, a):
        return self.p_ref + self.beta * ((a / self.area) ** 0.5 - 1)

    def area_at(self, p: float) -> float:
        stretch = 1 + (p - self.p_ref) / self.beta
        if not stretch > 0:
            raise ParameterError("the vessel would collapse at this pressure")
        return self.area * stretch * stretch

    def speed_squared(self, a):
        """c^2 = (A/rho) dp/dA."""
        return self.beta / (2 * self.rho) * (a / self.area) ** 0.5

    def potential(self, a):
        """Integral of c^2 dA, the pressure part of the momentum flux."""
        return self.beta / (3 * self.rho * self.area ** 0.5) * a * a ** 0.5

    def impedance(self, a: float | None = None) -> float:
        """Characteristic impedance rho c/A without friction."""
        a = self.area if a is None else a
        return self.rho * math.sqrt(self.speed_squared(a)) / a


@dataclass(frozen=True)
class Terminal:
    """Three-element Windkessel. c = 0 leaves the pure resistance r1 + r2."""

    r1: float
    r2: float
    c: float
    p_out: float = 0.0

    def __post_init__(self) -> None:
        for name in ("r1", "r2", "c", "p_out"):
            object.__setattr__(self, name, _finite_number(name, getattr(self, name)))
        if self.r1 < 0 or self.r2 < 0 or self.c < 0 or self.r1 + self.r2 <= 0:
            raise ParameterError("resistances and compliance must not be negative")

    @classmethod
    def from_bed(cls, bed: Bed, venous_mmhg: float) -> "Terminal":
        """The contract bed in SI units."""
        return cls(bed.rp * RESISTANCE, bed.rd * RESISTANCE, bed.c * COMPLIANCE, venous_mmhg * MMHG)

    def impedance(self, omega: float) -> complex:
        return self.r1 + self.r2 / (1 + 1j * omega * self.r2 * self.c)


# --------------------------------------------------------------------------
# Finite-volume scheme
# --------------------------------------------------------------------------

@dataclass
class Record:
    """Face values at the middle of each time step and stored volume after it."""

    dt: float
    time: np.ndarray
    p_in: np.ndarray
    q_in: np.ndarray
    p_mid: np.ndarray
    q_mid: np.ndarray
    p_out: np.ndarray
    q_out: np.ndarray
    q_bed: np.ndarray      # flow leaving the bed
    volume: np.ndarray     # 1D volume plus C Pc, one more entry than steps
    a_mid: np.ndarray
    largest_courant: float

    def last(self, count: int) -> "Record":
        cut = {k: getattr(self, k)[-count:] for k in ("time", "p_in", "q_in", "p_mid", "q_mid", "p_out", "q_out", "q_bed", "a_mid")}
        return replace(self, volume=self.volume[-count - 1:], **cut)


def _slopes(u: np.ndarray) -> np.ndarray:
    s = np.empty_like(u)
    s[1:-1] = 0.5 * (u[2:] - u[:-2])
    s[0] = -1.5 * u[0] + 2 * u[1] - 0.5 * u[2]
    s[-1] = 1.5 * u[-1] - 2 * u[-2] + 0.5 * u[-3]
    return s


def _speeds(v: Artery, a: float, q: float) -> tuple[float, float]:
    u = q / a
    root = math.sqrt(v.speed_squared(a) + v.alpha * (v.alpha - 1) * u * u)
    return v.alpha * u - root, v.alpha * u + root


def solve(v: Artery, bed: Terminal, *, cells: int, dt: float, steps: int, flow: Callable[[float], float] | None = None,
          pressure: Callable[[float], float] | None = None, start: tuple[float, float, float] | None = None, leak: float = 0.0) -> Record:
    """March from uniform (area, flow) and bed pressure Pc = start.

    Exactly one of flow(t) and pressure(t) prescribes the inlet. leak is a test
    hook: this fraction of the outlet flow is lost between the two models.
    """
    if (flow is None) == (pressure is None):
        raise ParameterError("prescribe either the inlet flow or the inlet pressure")
    if cells < 4 or steps < 1:
        raise ParameterError("at least four cells and one step are needed")
    dt, dx = _positive("dt", dt), v.length / cells
    a0, q0, pc = start or (v.area, 0.0, bed.p_out)
    a, q = np.full(cells, float(a0)), np.full(cells, float(q0))
    k, alpha, ratio = v.friction, v.alpha, dt / dx
    names = ("p_in", "q_in", "p_mid", "q_mid", "p_out", "q_out", "q_bed", "a_mid")
    log = {name: np.empty(steps) for name in names}
    volume, worst = np.empty(steps + 1), 0.0
    volume[0] = a.sum() * dx + bed.c * pc
    half = cells // 2  # the face in the middle when the number of cells is even
    if bed.c > 0:  # implicit midpoint rule: Pc(middle) = held + gain Q
        weight = 2 * bed.c / dt + (1 / bed.r2 if bed.r2 else math.inf)
    f1, f2 = np.empty(cells + 1), np.empty(cells + 1)
    for n in range(steps):
        t = (n + 0.5) * dt
        sa, sq = 0.5 * _slopes(a), 0.5 * _slopes(q)
        al, ar, ql, qr = a - sa, a + sa, q - sq, q + sq
        change1 = -0.5 * ratio * (qr - ql)
        change2 = -0.5 * ratio * (alpha * (qr * qr / ar - ql * ql / al) + v.potential(ar) - v.potential(al)) - 0.5 * dt * k * q / a
        al, ar, ql, qr = al + change1, ar + change1, ql + change2, qr + change2

        # interior faces: HLL flux
        left_a, left_q, right_a, right_q = ar[:-1], qr[:-1], al[1:], ql[1:]
        ul, ur = left_q / left_a, right_q / right_a
        rl = np.sqrt(v.speed_squared(left_a) + alpha * (alpha - 1) * ul * ul)
        rr = np.sqrt(v.speed_squared(right_a) + alpha * (alpha - 1) * ur * ur)
        low, high = np.minimum(alpha * ul - rl, alpha * ur - rr), np.maximum(alpha * ul + rl, alpha * ur + rr)
        if not (low.max() < 0 < high.min()):
            raise ArithmeticError(f"flow is not subcritical at t = {t:.6g} s")
        worst = max(worst, ratio * max(-low.min(), high.max()))
        fl, fr = alpha * left_q * ul + v.potential(left_a), alpha * right_q * ur + v.potential(right_a)
        f1[1:-1] = (high * left_q - low * right_q + low * high * (right_a - left_a)) / (high - low)
        f2[1:-1] = (high * fl - low * fr + low * high * (right_q - left_q)) / (high - low)

        # inlet: dQ = lambda_plus dA along the wave that leaves the vessel here
        sa_, sq_ = al[0], ql[0]
        ba, bq = sa_, sq_
        if flow is not None:
            bq = flow(t)
            for _ in range(4):
                ba = sa_ + (bq - sq_) / _speeds(v, 0.5 * (ba + sa_), 0.5 * (bq + sq_))[1]
        else:
            ba = v.area_at(pressure(t))
            for _ in range(4):
                bq = sq_ + (ba - sa_) * _speeds(v, 0.5 * (ba + sa_), 0.5 * (bq + sq_))[1]
        f1[0], f2[0] = bq, alpha * bq * bq / ba + v.potential(ba)
        log["p_in"][n], log["q_in"][n] = v.pressure(ba), bq

        # outlet: dQ = lambda_minus dA, coupled to the bed at the middle of the step
        if bed.c > 0 and bed.r2 > 0:
            held, gain = (2 * bed.c / dt * pc + bed.p_out / bed.r2) / weight, 1 / weight
        else:
            held, gain = bed.p_out, bed.r2
        gain *= 1 - leak
        sa_, sq_ = ar[-1], qr[-1]
        ba, bq = sa_, sq_
        for _ in range(30):
            lam = _speeds(v, 0.5 * (ba + sa_), 0.5 * (bq + sq_))[0]
            bq = sq_ + lam * (ba - sa_)
            miss = v.pressure(ba) - held - (bed.r1 + gain) * bq
            slope = v.rho * v.speed_squared(ba) / ba - (bed.r1 + gain) * lam
            move = miss / slope
            ba -= move
            if abs(move) <= 1e-15 * ba:
                break
        else:
            raise ArithmeticError("outlet coupling did not converge")
        bq = sq_ + _speeds(v, 0.5 * (ba + sa_), 0.5 * (bq + sq_))[0] * (ba - sa_)
        f1[-1], f2[-1] = bq, alpha * bq * bq / ba + v.potential(ba)
        middle = held + gain * bq
        log["p_out"][n], log["q_out"][n] = v.pressure(ba), bq
        log["q_bed"][n] = (middle - bed.p_out) / bed.r2 if bed.r2 else bq
        if bed.c > 0 and bed.r2 > 0:
            pc = 2 * middle - pc

        # conservative update; friction at the middle of the step
        ma, mq = 0.5 * (al + ar), 0.5 * (ql + qr)
        log["a_mid"][n] = 0.5 * (left_a[half - 1] + right_a[half - 1])
        log["p_mid"][n], log["q_mid"][n] = v.pressure(log["a_mid"][n]), f1[half]
        a = a - ratio * (f1[1:] - f1[:-1])
        q = q - ratio * (f2[1:] - f2[:-1]) - dt * k * mq / ma
        if not a.min() > 0:
            raise ArithmeticError(f"negative area at t = {t:.6g} s")
        volume[n + 1] = a.sum() * dx + bed.c * pc
    if worst > 1:
        raise ArithmeticError(f"Courant number {worst:.3f} exceeds 1; use more steps")
    return Record(dt, (np.arange(steps) + 0.5) * dt, volume=volume, largest_courant=worst, **log)


def balance(r: Record) -> np.ndarray:
    """Volume that appears or vanishes in each step (m^3); zero in exact arithmetic."""
    return np.diff(r.volume) - r.dt * (r.q_in - r.q_bed)


def steps_for(v: Artery, cells: int, period: float, courant: float = 0.8, margin: float = 1.25) -> int:
    """Whole number of steps per period for a given Courant number at the reference state."""
    return math.ceil(period * margin * math.sqrt(v.speed_squared(v.area)) * cells / (courant * v.length))


# --------------------------------------------------------------------------
# Independent reference: linear transmission line
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class Line:
    """Complex amplitudes per unit inlet amplitude (time factor exp(i omega t))."""

    p_in: complex
    q_in: complex
    p_out: complex
    q_out: complex
    propagation: complex   # gamma, 1/m
    characteristic: complex  # Zc
    reflection: complex    # at the outlet, for pressure


def line_response(v: Artery, load: complex, omega: float, area: float | None = None, given: str = "flow") -> Line:
    """Small harmonic waves about rest at constant area.

    rho/A Q_t + p_x = -R Q and C p_t + Q_x = 0 per unit length, with
    R = 2 (zeta + 2) pi mu/A^2 and C = dA/dp.
    """
    a = v.area if area is None else area
    series = 2 * (v.zeta + 2) * math.pi * v.mu / a ** 2 + 1j * omega * v.rho / a
    shunt = 1j * omega * 2 * math.sqrt(a * v.area) / v.beta
    gamma, zc = cmath.sqrt(series * shunt), cmath.sqrt(series / shunt)
    if gamma.real < 0:
        gamma = -gamma
    if zc.real < 0:
        zc = -zc
    # Values at the outlet carried back to the inlet.
    cosh, sinh = cmath.cosh(gamma * v.length), cmath.sinh(gamma * v.length)
    p_in, q_in = load * cosh + zc * sinh, cosh + load / zc * sinh
    scale = q_in if given == "flow" else p_in
    return Line(p_in / scale, q_in / scale, load / scale, 1 / scale, gamma, zc, (load - zc) / (load + zc))


def harmonic(samples: np.ndarray, times: np.ndarray, omega: float) -> complex:
    """Coefficient z in Re(z exp(i omega t)) over whole periods."""
    return complex(2 * np.mean(samples * np.exp(-1j * omega * times)))
