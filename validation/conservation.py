"""Conservation audit rebuilt from pressures, resistances and compliance.

The storage and balance columns of a submitted file are claims to be tested,
never inputs. In a compliant compartment qin and qout differ at each instant;
what must vanish is qin - qout - C dPc/dt, and the cycle integral of qin - qout.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Sequence

from spec import Bed


@dataclass(frozen=True)
class Reconstruction:
    """Quantities recomputed from pa, pv, pc and the contract parameters only."""

    qin: list[float]
    qout: list[float]
    storage: list[float]
    residual: list[float]


def column(rows: Sequence[dict], name: str) -> list[float]:
    return [row[name] for row in rows]


def reconstruct(rows: Sequence[dict], bed: Bed, period: float) -> Reconstruction:
    """rows must be one complete branch; the predecessor of step 1 is step n."""
    h = period / len(rows)
    qin, qout, storage, residual = [], [], [], []
    for k, row in enumerate(rows):
        qi = (row["pa_mmHg"] - row["pc_mmHg"]) / bed.rp
        qo = (row["pc_mmHg"] - row["pv_mmHg"]) / bed.rd
        st = bed.c * (row["pc_mmHg"] - rows[k - 1]["pc_mmHg"]) / h
        qin.append(qi)
        qout.append(qo)
        storage.append(st)
        residual.append(qi - qo - st)
    return Reconstruction(qin, qout, storage, residual)


def recorded_residual(rows: Sequence[dict], bed: Bed, period: float) -> list[float]:
    """Mass balance of the recorded flows against storage rebuilt from pressure."""
    h = period / len(rows)
    return [
        row["qin_ml_s"] - row["qout_ml_s"]
        - bed.c * (row["pc_mmHg"] - rows[k - 1]["pc_mmHg"]) / h
        for k, row in enumerate(rows)
    ]


def cycle_volume(values: Sequence[float], period: float) -> float:
    """Right-endpoint cycle integral in mL (exact for the backward-Euler balance)."""
    return math.fsum(values) * period / len(values)


def mean(values: Sequence[float]) -> float:
    return math.fsum(values) / len(values)


def periodic_closure(rows: Sequence[dict], bed: Bed, period: float) -> float:
    """March one full cycle from the recorded last sample; return the mismatch.

    Zero (to round-off) only if the recorded end state is the periodic fixed
    point for the recorded drive. A start-up transient shows up here even when
    every individual step after the first one balances.
    """
    n = len(rows)
    mu = (period / n) / bed.tau
    start = rows[-1]["pc_mmHg"] - rows[-1]["pv_mmHg"]
    x = start
    for row in rows:
        x = (x + mu * (bed.rd / bed.total_resistance) * (row["pa_mmHg"] - row["pv_mmHg"])) / (1.0 + mu)
    return x - start


def implied_parameters(rows: Sequence[dict], period: float) -> dict[str, float | None]:
    """Least-squares Rp, Rd, C implied by the recorded columns (diagnosis only)."""
    h = period / len(rows)

    def slope(x: list[float], y: list[float]) -> float | None:
        denominator = math.fsum(v * v for v in x)
        return math.fsum(a * b for a, b in zip(x, y)) / denominator if denominator else None

    rate = [(row["pc_mmHg"] - rows[k - 1]["pc_mmHg"]) / h for k, row in enumerate(rows)]
    return {
        "rp": slope(column(rows, "qin_ml_s"), [r["pa_mmHg"] - r["pc_mmHg"] for r in rows]),
        "rd": slope(column(rows, "qout_ml_s"), [r["pc_mmHg"] - r["pv_mmHg"] for r in rows]),
        "c": slope(rate, [r["qin_ml_s"] - r["qout_ml_s"] for r in rows]),
    }


def worst(values: Sequence[float]) -> tuple[float, int]:
    """Largest absolute value and its 1-based step."""
    index = max(range(len(values)), key=lambda k: abs(values[k]))
    return abs(values[index]), index + 1
