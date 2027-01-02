"""R5: array mathematics for pressure and flow of a kidney.

    beats(), transfer(), fit(), prediction_error(), compare()

These functions work on arrays that are already in memory; the tests feed them
synthetic signals. The four record operations fetch(), load(), pilot() and main()
are closed: see record_access.py. Running this file prints the refusal as one
JSON line and ends with status 4. No command of this repository obtains or opens
an animal recording.

History: until 2027-01-02 this file could download and read one recording of
rabbit 716 (commit 5a3c58b). Its published summary is
reports/claude/results/r5_pilot.json. Needs NumPy and SciPy.
"""

from __future__ import annotations

import sys
from typing import NoReturn

import record_access

if __name__ == "__main__":  # before any other import, argument or path
    sys.exit(record_access.refuse_command("renal_pulse.main"))

import hashlib
import math
from dataclasses import dataclass

import numpy as np
from scipy.optimize import least_squares

HARMONICS = 10


# --------------------------------------------------------------------------
# Record operations: closed
# --------------------------------------------------------------------------

def fetch(*_: object, **__: object) -> NoReturn:
    """Used to download one file of the Figshare record."""
    record_access.refuse("renal_pulse.fetch")


def load(*_: object, **__: object) -> NoReturn:
    """Used to parse a recording and its beat marks."""
    record_access.refuse("renal_pulse.load")


def pilot(*_: object, **__: object) -> NoReturn:
    """Used to analyse the development animal."""
    record_access.refuse("renal_pulse.pilot")


def main(*_: object, **__: object) -> int:
    return record_access.refuse_command("renal_pulse.main")


# --------------------------------------------------------------------------
# Checks on values that are already in memory
# --------------------------------------------------------------------------

def verified(raw: bytes, md5: str) -> bytes:
    """The same bytes if their digest is the stated one."""
    if hashlib.md5(raw).hexdigest() != md5:
        raise ValueError("checksum mismatch")
    return raw


def recording(samples: np.ndarray, marks: np.ndarray) -> tuple[np.ndarray, np.ndarray, float]:
    """Samples (time, pressure, two flows in mL/s), beat edges and the median beat period.

    samples holds time (s), pressure (mmHg) and two flows (mL/min) at 1 kHz; marks holds beat times (s).
    """
    a = np.array(samples, dtype=float)
    if a.ndim != 2 or a.shape[1] != 4 or not np.isfinite(a).all() or np.abs(np.diff(a[:, 0]) - 1e-3).max() > 1e-5:
        raise ValueError("unexpected layout or sampling")
    edges = np.rint((np.asarray(marks, dtype=float) - a[0, 0]) * 1000).astype(int)
    length = np.diff(edges)
    if edges[0] < 0 or edges[-1] >= len(a) or (length < 150).any() or (length > 600).any():
        raise ValueError("beat marks do not fit the recording")
    a[:, 2:] /= 60
    return a, edges, float(np.median(length)) / 1000


# --------------------------------------------------------------------------
# Transfer function and candidate models
# --------------------------------------------------------------------------

def beats(signal: np.ndarray, edges: np.ndarray, count: int = HARMONICS) -> np.ndarray:
    """Mean and Fourier coefficients of every beat after removing the drift from its start to its end.

    A row holds the mean and then z_k, with signal = mean + Re sum z_k exp(2 pi i k t/T).
    """
    rows = []
    k = np.arange(1, count + 1)
    for i, j in zip(edges[:-1], edges[1:]):
        n = np.arange(j - i)
        s = signal[i:j] - (signal[j] - signal[i]) * n / (j - i)
        rows.append(np.concatenate([[s.mean()], 2 / (j - i) * (np.exp(-2j * math.pi * np.outer(k, n) / (j - i)) @ s)]))
    return np.array(rows)


@dataclass(frozen=True)
class Transfer:
    """Flow per pressure at the harmonics of the heart rate, without assuming a structure."""

    omega: np.ndarray
    admittance: np.ndarray
    coherence: np.ndarray
    weight: np.ndarray         # size of the pressure harmonic over the size of all pulsatile flow
    pressure: float            # means
    flow: float

    @property
    def resistance(self) -> float:
        return self.pressure / self.flow


def transfer(p: np.ndarray, q: np.ndarray, period: float) -> Transfer:
    a, b = p[:, 1:], q[:, 1:]
    cross, power = (np.conj(a) * b).sum(0), (np.abs(a) ** 2).sum(0)
    y = cross / power
    coherence = np.abs(cross) ** 2 / (power * (np.abs(b) ** 2).sum(0))
    weight = np.sqrt(power / (np.abs(b) ** 2).sum())
    return Transfer(2 * math.pi / period * np.arange(1, a.shape[1] + 1), y, coherence, weight, float(p[:, 0].real.mean()), float(q[:, 0].real.mean()))


# --------------------------------------------------------------------------
# Candidate models. x = ln Rp, ln Rd, ln C, delay (s), ln L
# --------------------------------------------------------------------------

def impedance(x: np.ndarray, omega: np.ndarray) -> np.ndarray:
    """Pressure per flow; delay > 0 means that the flow signal is late."""
    s = 1j * omega
    rd, c = math.exp(x[1]), math.exp(x[2])
    return (math.exp(x[0]) + rd / (1 + s * rd * c) + s * math.exp(x[4])) * np.exp(s * x[3])


# name -> (free parameters, whether Rp + Rd must equal mean pressure over mean flow)
MODELS = {"resistance": ((), True), "RCR": ((0, 1, 2), True), "RCR, delay": ((0, 1, 2, 3), True), "RCR, delay, own static level": ((0, 1, 2, 3), False),
          "RCR, delay, own static level, inertia": ((0, 1, 2, 3, 4), False)}


@dataclass(frozen=True)
class Fitted:
    model: str
    parameters: np.ndarray
    misfit: float              # part of the flow error that is due to the structure

    def admittance(self, h: Transfer) -> np.ndarray:
        if self.model == "resistance":
            return np.full(len(h.omega), 1 / h.resistance, complex)
        return 1 / impedance(self.parameters, h.omega)


def fit(h: Transfer, model: str, seed: int = 0) -> Fitted:
    """Least squares of the flow itself.

    For beats of equal length the squared error of the predicted flow is the
    misfit squared plus the squared error of the transfer function without
    structure, so the fit minimises exactly what is judged afterwards.
    """
    free, tied = MODELS[model]
    if not free:
        return Fitted(model, np.empty(0), float(np.linalg.norm((1 / h.resistance - h.admittance) * h.weight)))
    rng, free, best = np.random.default_rng(seed), list(free), None
    r = h.resistance
    for _ in range(24):
        share, tau = rng.uniform(0.03, 0.4), 0.3 / h.omega[0] * 10 ** rng.uniform(-1, 1)
        x = np.array([math.log(share * r), math.log((1 - share) * r), math.log(tau / (share * r)), rng.uniform(0, 0.01) if 3 in free else 0.0, -80.0])
        if 4 in free:
            x[4] = math.log(r / h.omega[-1] * rng.uniform(0.02, 0.3))

        def miss(y: np.ndarray) -> np.ndarray:
            x[free] = y
            e = (1 / impedance(x, h.omega) - h.admittance) * h.weight
            tie = [math.log((math.exp(x[0]) + math.exp(x[1])) / r) / 0.01] if tied else []
            return np.concatenate([e.real, e.imag, tie])

        low = np.where(np.array(free) == 3, -0.05, -30.0)
        found = least_squares(miss, x[free], bounds=(low, np.where(np.array(free) == 3, 0.05, 30.0)), x_scale=np.where(np.array(free) == 3, 0.01, 1.0), max_nfev=300, xtol=1e-12, ftol=1e-12, gtol=1e-12)
        if best is None or found.cost < best[0]:
            miss(found.x)
            best = found.cost, x.copy()
    return Fitted(model, best[1], math.sqrt(2 * best[0]))


def prediction_error(p: np.ndarray, q: np.ndarray, admittance: np.ndarray) -> float:
    """Error of the pulsatile flow predicted beat by beat from the pressure, relative to that flow."""
    return float(np.sqrt((np.abs(p[:, 1:] * admittance - q[:, 1:]) ** 2).sum() / (np.abs(q[:, 1:]) ** 2).sum()))


def compare(p: np.ndarray, q: np.ndarray, period: float) -> dict:
    """Fit on the first half of the beats, predict the second half."""
    half = len(p) // 2
    h = transfer(p[:half], q[:half], period)
    rows = {}
    for name in MODELS:
        f = fit(h, name)
        row = {"error": prediction_error(p[half:], q[half:], f.admittance(h)), "misfit": f.misfit}
        if len(f.parameters):
            rp, rd, c = np.exp(f.parameters[:3])
            row.update(rp_share=float(rp / h.resistance), dynamic_over_static=float((rp + rd) / h.resistance), compliance=float(c), delay_ms=1e3 * float(f.parameters[3]), inertance=float(math.exp(f.parameters[4])))
        rows[name] = row
    whole = transfer(p, q, period)
    return {"beats": len(p), "heart_rate_hz": 1 / period, "mean_pressure": whole.pressure, "mean_flow_ml_min": 60 * whole.flow, "resistance": whole.resistance,
            "impedance_over_resistance": (1 / np.abs(whole.admittance) / whole.resistance).tolist(), "phase": (-np.angle(whole.admittance)).tolist(), "coherence": whole.coherence.tolist(),
            "without_structure": prediction_error(p[half:], q[half:], h.admittance), "models": rows}
