"""Independent discrete periodic references for backward Euler.

Backward Euler on tau x' + x = (Rd/R) D gives, with h = T/n and mu = h/tau,

    (1 + mu) x_k - x_{k-1} = g_k,     g_k = h D_k / (C Rp),     x_0 = x_n.

The n equations form a cyclic (circulant) linear system. Three routes solve it:

    transfer_solution   closed-form discrete transfer function G(exp(i w h))
    circulant_solution  explicit circulant inverse for arbitrary drive samples
    decimal_solution    50-digit decimal arithmetic, exposes binary round-off

None of them marches from a zero state and adds an offset, which is the
algorithm described for the primary solver in docs/MODEL.md.
"""

from __future__ import annotations

import math
from decimal import Decimal, localcontext
from typing import Sequence

from analytical_reference import State, periodic_state, steady_x, transfer_x
from spec import Bed, Drive, ParameterError


def _check_steps(n: int) -> int:
    if isinstance(n, bool) or not isinstance(n, int) or n < 1:
        raise ParameterError(f"step count must be a positive integer, got {n!r}")
    return n


def amplification_factor(bed: Bed, h: float) -> float:
    """Homogeneous growth per step, 1/(1 + h/tau).

    It lies in (0, 1) for every h > 0: backward Euler is unconditionally stable,
    monotone, and tends to zero for stiff steps (L-stable).
    """
    return 1.0 / (1.0 + h / bed.tau)


def discrete_transfer(bed: Bed, omega: float, h: float) -> complex:
    """G = (Rd/R) mu / (mu + 1 - exp(-i w h)), written without cancellation."""
    mu, theta = h / bed.tau, omega * h
    denominator = complex(mu + 2.0 * math.sin(0.5 * theta) ** 2, math.sin(theta))
    return (bed.rd / bed.total_resistance) * mu / denominator


def _states(bed: Bed, drive: Drive, x: Sequence[float], dp: Sequence[float]) -> list[State]:
    h = drive.period / len(x)
    return [
        State(
            x=x[k],
            pc=drive.pv + x[k],
            qin=(dp[k] - x[k]) / bed.rp,
            qout=x[k] / bed.rd,
            storage=bed.c * (x[k] - x[k - 1]) / h,  # x[-1] closes the cycle
        )
        for k in range(len(x))
    ]


def transfer_solution(bed: Bed, drive: Drive, n: int) -> list[State]:
    """States at t_k = kT/n for k = 1..n from the discrete transfer function."""
    _check_steps(n)
    h = drive.period / n
    # At n = 1 and n = 2 every sample of the sine is zero; the formula still holds.
    phasor = drive.amplitude * discrete_transfer(bed, drive.omega, h)
    mean = steady_x(bed, drive.mean)
    x, dp = [], []
    for k in range(1, n + 1):
        angle = 2.0 * math.pi * ((k % n) / n)
        x.append(mean + phasor.real * math.sin(angle) + phasor.imag * math.cos(angle))
        dp.append(drive.dp_at_step(k, n))
    return _states(bed, drive, x, dp)


def circulant_solution(bed: Bed, dp: Sequence[float], period: float) -> list[float]:
    """Solve the cyclic system for arbitrary periodic drive samples dp[0..n-1].

    dp[k] belongs to t_{k+1}. The first column of the inverse of the circulant
    matrix is a^(j+1) / (1 - a^n); 1 - a^n uses expm1/log1p so that very slow
    branches (tau much longer than T) do not lose digits to cancellation.
    """
    n = _check_steps(len(dp))
    h = period / n
    mu = h / bed.tau
    log_growth = math.log1p(mu)
    closure = -math.expm1(-n * log_growth)
    gain = h / (bed.c * bed.rp)
    kernel = [gain * math.exp(-(j + 1) * log_growth) / closure for j in range(n)]
    return [math.fsum(kernel[j] * dp[k - j] for j in range(n)) for k in range(n)]


def circulant_states(bed: Bed, drive: Drive, n: int) -> list[State]:
    dp = [drive.dp_at_step(k, n) for k in range(1, n + 1)]
    return _states(bed, drive, circulant_solution(bed, dp, drive.period), dp)


# --------------------------------------------------------------------------
# High-precision route
# --------------------------------------------------------------------------

def _decimal_pi() -> Decimal:
    """Machin's formula pi = 16 atan(1/5) - 4 atan(1/239) at current precision."""
    def atan_inverse(m: int) -> Decimal:
        term = Decimal(1) / m
        total, k, square = term, 1, m * m
        while True:
            term /= -square
            k += 2
            updated = total + term / k
            if updated == total:
                return total
            total = updated
    return 16 * atan_inverse(5) - 4 * atan_inverse(239)


def _decimal_sin(angle: Decimal) -> Decimal:
    term = total = angle
    k = 1
    while True:
        term *= -angle * angle / ((k + 1) * (k + 2))
        k += 2
        updated = total + term
        if updated == total:
            return total
        total = updated


def decimal_solution(bed: Bed, drive: Drive, n: int, digits: int = 50) -> list[Decimal]:
    """x_1..x_n of the discrete periodic problem in decimal arithmetic."""
    _check_steps(n)
    with localcontext() as ctx:
        ctx.prec = digits + 10
        rp, rd, c = (Decimal(v) for v in (bed.rp, bed.rd, bed.c))
        h = Decimal(drive.period) / n
        a = 1 / (1 + h / c * (1 / rp + 1 / rd))
        two_pi = 2 * _decimal_pi()
        g = []
        for k in range(1, n + 1):
            # Reduce to (-1/2, 1/2] of a cycle so the Taylor series stays short.
            m = k % n
            fraction = Decimal(m - n if 2 * m > n else m) / n
            dp = Decimal(drive.mean) + Decimal(drive.amplitude) * _decimal_sin(two_pi * fraction)
            g.append(h * dp / (c * rp))
        # Horner evaluation of the circulant inverse for x_n, then forward steps.
        accumulator = Decimal(0)
        for value in g:
            accumulator = a * (accumulator + value)
        x = accumulator / (1 - a**n)
        result = []
        for value in g:
            x = a * (x + value)
            result.append(x)
        return result


# --------------------------------------------------------------------------
# Truncation error of the scheme, known in closed form
# --------------------------------------------------------------------------

def truncation_phasor(bed: Bed, drive: Drive, n: int) -> complex:
    """Exact phasor of (discrete - continuous) x at the grid points."""
    h = drive.period / n
    return drive.amplitude * (
        discrete_transfer(bed, drive.omega, h) - transfer_x(bed, drive.omega)
    )


def leading_truncation_amplitude(bed: Bed, drive: Drive, n: int) -> float:
    """O(h) term: |A| |H| w^2 h tau / (2 sqrt(1 + w^2 tau^2))."""
    w, h, tau = drive.omega, drive.period / n, bed.tau
    gain = abs(drive.amplitude) * abs(transfer_x(bed, w))
    return gain * w * w * h * tau / (2.0 * math.hypot(1.0, w * tau))


def continuous_samples(bed: Bed, drive: Drive, n: int) -> list[State]:
    return [periodic_state(bed, drive, k * drive.period / n) for k in range(1, n + 1)]


FIELDS = ("pc", "qin", "qout", "storage")


def max_error(left: Sequence[State], right: Sequence[State], field: str) -> float:
    if len(left) != len(right):
        raise ParameterError("sample counts differ")
    return max(abs(getattr(a, field) - getattr(b, field)) for a, b in zip(left, right))
