"""Exact solutions of the bilateral three-element Windkessel (RCR) network.

Independent derivation; the primary solver was not consulted. With
x = Pc - Pv, D(t) = Pa - Pv, R = Rp + Rd and tau = C*Rp*Rd/R, each branch obeys

    C x' = (D - x)/Rp - x/Rd      <=>      tau x' + x = (Rd/R) D(t)

which is a stable linear first-order ODE. See reports/claude/DERIVATION.md.
"""

from __future__ import annotations

import cmath
import math
from dataclasses import dataclass
from typing import Mapping

from spec import Bed, Drive, ParameterError


@dataclass(frozen=True)
class State:
    """Branch state at one instant. Pressure in mmHg, flows in mL/s."""

    x: float
    pc: float
    qin: float
    qout: float
    storage: float


# --------------------------------------------------------------------------
# Steady states
# --------------------------------------------------------------------------

def steady_flow(bed: Bed, dp: float) -> float:
    """Flow through one branch at a constant pressure difference."""
    return dp / bed.total_resistance


def steady_x(bed: Bed, dp: float) -> float:
    """Intermediate pressure relative to the venous side at constant dp."""
    return dp * (bed.rd / bed.total_resistance)


def parallel_resistance(beds: Mapping[str, Bed]) -> float:
    """Equivalent resistance of all branches; conductances add."""
    if not beds:
        raise ParameterError("at least one branch is required")
    return 1.0 / math.fsum(1.0 / bed.total_resistance for bed in beds.values())


def steady_fixed_pressure(beds: Mapping[str, Bed], dp: float) -> dict[str, float]:
    """Boundary condition A: the pressure difference is prescribed.

    Branches decouple. Changing one branch cannot affect the other; that is a
    mathematical consequence of the boundary condition, not an observation.
    """
    return {side: steady_flow(bed, dp) for side, bed in beds.items()}


def steady_fixed_total_flow(
    beds: Mapping[str, Bed], total: float
) -> tuple[float, dict[str, float]]:
    """Boundary condition B: the summed branch flow is prescribed.

    Returns the pressure difference that results and the individual flows.
    Branches are coupled through the common pressure.
    """
    dp = total * parallel_resistance(beds)
    return dp, steady_fixed_pressure(beds, dp)


def steady_sensitivities(bed: Bed, dp: float) -> dict[str, float]:
    """Partial derivatives of steady flow Q and x at fixed dp.

    dQ/dRp == dQ/dRd: mean flow alone cannot separate the two resistances.
    Compliance never enters a steady state.
    """
    r = bed.total_resistance
    return {
        "dq_drp": -dp / r**2,
        "dq_drd": -dp / r**2,
        "dq_dc": 0.0,
        "dx_drp": -dp * bed.rd / r**2,
        "dx_drd": dp * bed.rp / r**2,
        "dx_dc": 0.0,
    }


# --------------------------------------------------------------------------
# Frequency response (phasor convention: D(t) = Im[D exp(i w t)])
# --------------------------------------------------------------------------

def transfer_x(bed: Bed, omega: float) -> complex:
    """x / D = Rd / (Rp + Rd + i w C Rp Rd)."""
    return (bed.rd / bed.total_resistance) / complex(1.0, omega * bed.tau)


def transfer_qin(bed: Bed, omega: float) -> complex:
    """Input admittance (1 + i w C Rd) / (Rp + Rd + i w C Rp Rd)."""
    numerator = complex(1.0, omega * bed.c * bed.rd)
    return numerator / (bed.total_resistance * complex(1.0, omega * bed.tau))


def transfer_qout(bed: Bed, omega: float) -> complex:
    """Outflow admittance; mean gain 1/R with a low-pass roll-off."""
    return 1.0 / (bed.total_resistance * complex(1.0, omega * bed.tau))


def transfer_storage(bed: Bed, omega: float) -> complex:
    """Storage rate C x' = i w C x, equal to qin - qout at every frequency."""
    return complex(0.0, omega * bed.c) * transfer_x(bed, omega)


def amplitude_phase(value: complex) -> tuple[float, float]:
    """Gain and phase in radians; negative phase means lagging the drive."""
    return abs(value), cmath.phase(value)


# --------------------------------------------------------------------------
# Periodic and transient solutions
# --------------------------------------------------------------------------

def _harmonic(mean: float, phasor: complex, angle: float) -> float:
    return mean + phasor.real * math.sin(angle) + phasor.imag * math.cos(angle)


def periodic_state(bed: Bed, drive: Drive, t: float) -> State:
    """Exact continuous periodic solution; phase origin at t = 0 of the sine."""
    angle = 2.0 * math.pi * math.fmod(t / drive.period, 1.0)
    w, amp = drive.omega, drive.amplitude
    mean_q = steady_flow(bed, drive.mean)
    x = _harmonic(steady_x(bed, drive.mean), amp * transfer_x(bed, w), angle)
    return State(
        x=x,
        pc=drive.pv + x,
        qin=_harmonic(mean_q, amp * transfer_qin(bed, w), angle),
        qout=_harmonic(mean_q, amp * transfer_qout(bed, w), angle),
        storage=_harmonic(0.0, amp * transfer_storage(bed, w), angle),
    )


def initial_value_x(bed: Bed, drive: Drive, x0: float, t: float) -> float:
    """Forced plus homogeneous solution for an arbitrary initial value."""
    offset = x0 - periodic_state(bed, drive, 0.0).x
    return periodic_state(bed, drive, t).x + offset * math.exp(-t / bed.tau)


def periodic_x0_by_quadrature(bed: Bed, drive: Drive, panels: int = 512) -> float:
    """Second derivation of x(0): integrating factor plus periodic closure.

    x(0) = int_0^T exp(-(T-s)/tau) f(s) ds / (1 - exp(-T/tau)),
    f = D/(C Rp), evaluated with composite 5-point Gauss-Legendre quadrature.
    It shares no formula with periodic_state().
    """
    nodes = (0.0, 0.5384693101056831, 0.9061798459386640)
    weights = (0.5688888888888889, 0.4786286704993665, 0.2369268850561891)
    period, tau = drive.period, bed.tau
    width = period / panels
    terms = []
    for i in range(panels):
        mid = (i + 0.5) * width
        for node, weight in zip(nodes, weights):
            for sign in ((1.0,) if node == 0.0 else (1.0, -1.0)):
                s = mid + 0.5 * width * sign * node
                terms.append(weight * math.exp(-(period - s) / tau) * drive.dp(s))
    integral = 0.5 * width * math.fsum(terms) / (bed.c * bed.rp)
    return integral / -math.expm1(-period / tau)


def fixed_total_flow_phasors(
    beds: Mapping[str, Bed], total_phasor: complex, omega: float
) -> tuple[complex, dict[str, complex]]:
    """Dynamic boundary condition B in the frequency domain.

    A prescribed total inflow phasor splits by input admittance, so under this
    constraint a change in one branch alters the other at every harmonic.
    """
    admittance = {side: transfer_qin(bed, omega) for side, bed in beds.items()}
    dp = total_phasor / sum(admittance.values())
    return dp, {side: y * dp for side, y in admittance.items()}
