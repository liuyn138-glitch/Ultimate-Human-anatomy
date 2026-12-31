"""Fixed benchmark contract transcribed by hand from docs/MODEL.md (contract v1).

Nothing in this file is read from the submitted CSV or summary, and nothing is
imported from the primary implementation. Every number below is a synthetic
teaching parameter, not a physiological measurement.

Units used everywhere in this package:
    pressure mmHg | flow mL/s | resistance mmHg*s/mL | compliance mL/mmHg | time s
"""

from __future__ import annotations

import math
from dataclasses import dataclass


class ParameterError(ValueError):
    """Raised when a parameter is outside the mathematical domain of the model."""


def _finite_number(name: str, value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ParameterError(f"{name} must be a real number, got {value!r}")
    if not math.isfinite(value):
        raise ParameterError(f"{name} must be finite, got {value!r}")
    return float(value)


def _positive(name: str, value: object) -> float:
    number = _finite_number(name, value)
    if number <= 0.0:
        raise ParameterError(f"{name} must be strictly positive, got {value!r}")
    return number


@dataclass(frozen=True)
class Bed:
    """One renal branch: proximal resistance, distal resistance, compliance."""

    rp: float
    rd: float
    c: float

    def __post_init__(self) -> None:
        for name in ("rp", "rd", "c"):
            object.__setattr__(self, name, _positive(name, getattr(self, name)))

    @property
    def total_resistance(self) -> float:
        return self.rp + self.rd

    @property
    def tau(self) -> float:
        """Relaxation time C * (Rp parallel Rd), in seconds."""
        return self.c * self.rp * (self.rd / (self.rp + self.rd))


@dataclass(frozen=True)
class Drive:
    """Prescribed pressure difference mean + amplitude * sin(2 pi t / period)."""

    mean: float = 90.0
    amplitude: float = 15.0
    period: float = 1.0
    pv: float = 5.0

    def __post_init__(self) -> None:
        for name in ("mean", "amplitude", "pv"):
            object.__setattr__(self, name, _finite_number(name, getattr(self, name)))
        object.__setattr__(self, "period", _positive("period", self.period))

    @property
    def omega(self) -> float:
        return 2.0 * math.pi / self.period

    def dp(self, t: float) -> float:
        """Arterial minus venous pressure at time t."""
        return self.mean + self.amplitude * math.sin(self.omega * t)

    def dp_at_step(self, k: int, n: int) -> float:
        """Same as dp(k*T/n), with the phase reduced modulo one cycle first."""
        return self.mean + self.amplitude * math.sin(2.0 * math.pi * ((k % n) / n))


SCHEMA = "healthhub.rcr.v1"
SCHEME = "backward_euler/discrete_periodic"
STEPS = 240
DRIVE = Drive()
SIDES = ("L", "R")
CASES: dict[str, dict[str, Bed]] = {
    "symmetric": {"L": Bed(2.0, 8.0, 0.12), "R": Bed(2.0, 8.0, 0.12)},
    "left_rp_x2": {"L": Bed(4.0, 8.0, 0.12), "R": Bed(2.0, 8.0, 0.12)},
}
# Stated in the contract; check.py also derives them from the parameters above.
STATED_MEAN_FLOW = {
    ("symmetric", "L"): 9.0,
    ("symmetric", "R"): 9.0,
    ("left_rp_x2", "L"): 7.5,
    ("left_rp_x2", "R"): 9.0,
}
COLUMNS = (
    "case", "side", "step", "time_s", "pa_mmHg", "pv_mmHg", "pc_mmHg",
    "qin_ml_s", "qout_ml_s", "storage_ml_s", "balance_ml_s",
)

# Acceptance thresholds from docs/MODEL.md section 3 and prompts/CLAUDE.md section 2.
# They are software regression limits, not clinical accuracy statements.
TOL_FLOW = 1e-9            # mL/s: mean flow error, mass-balance residual
TOL_PERIODIC = 1e-9        # mmHg: discrete periodic closure
TOL_DISCRETE = 1e-9        # native units: agreement with the discrete reference
TOL_CONTINUOUS_PC = 0.08   # mmHg at 240 steps: backward-Euler truncation error
TOL_TIME = 1e-12           # s: timestamp agreement with k*T/n
RATIO_RANGE = (1.9, 2.1)   # accepted E_n / E_2n for a first-order scheme
CONVERGENCE_STEPS = (60, 120, 240, 480)
