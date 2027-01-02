"""R5B reference: causal forecasts of the next beat's mean flow from pressure alone.

Engine receives the flow of the calibration period once, and the pressure sample by
sample. At the calibration cutoff it fits every model. From then on, at each online
trigger, it seals the forecasts of both channels before the next sample is accepted.

Target at an announcement at sample b, for each channel Q:

    next_event   mean(Q[b+1 : e+1]), e = sample of the next announcement
    fixed_300    mean(Q[b+1 : b+301])

Models without a store of past pressure
    mean         mean of the training targets
    timing       regression on the last two intervals
    features     regression on the last beat: mean pressure, pressure at the trigger, pulse, interval
    history      ridge regression on 1.5 s of pressure in 25 ms bins (can imitate a store)
    strong       the best of these four, chosen on forward-only folds of the training period
Responses to one and the same extrapolated pressure
    memoryless   flow = a + G p
    reset        three-element bed whose store starts at the trigger pressure
    continuous   the same bed whose store has followed the past pressure

The bed in normal form is flow = a + G p + B (p - z), tau z' = p - z, with G, B >= 0;
G = 1/(Rp+Rd), B = G Rd/Rp, tau = C Rp Rd/(Rp+Rd). Nothing here imports hh/ or tools/.
Needs NumPy and SciPy.
"""

from __future__ import annotations

import copy
import hashlib
import json
import math
from dataclasses import dataclass, field

import numpy as np
from scipy.optimize import nnls
from scipy.signal import lfilter

from forecast_cases import CHANNELS, CUTOFF, lag_weights

HORIZONS = ("next_event", "fixed_300")
BASELINES = ("mean", "timing", "features", "history")
RESPONSES = ("memoryless", "reset", "continuous")
MODELS = BASELINES + ("strong",) + RESPONSES
SPAN, BIN = 1500, 25                       # history regression: samples back, samples per bin
REACH = 450                                # samples of extrapolated pressure
SHORTEST, LONGEST = 200, 450               # limits of a predicted interval
RIDGE = tuple(10.0 ** k for k in range(-1, 5))
TAUS = tuple(np.geomspace(0.010, 5.0, 28))
FOLDS = ((0.5, 0.6), (0.6, 0.7), (0.7, 0.8), (0.8, 0.9), (0.9, 1.0))
LEAST_ORIGINS = 60                         # fewer usable training origins: no forecasts at all
GAP = 300                                  # a missing sample this recent makes the forecaster abstain


class Detector:
    """Announces a beat when pressure has risen by 3 mmHg within 8 samples.

    It re-arms when the rise falls below 1 mmHg and stays silent for 165 samples
    after an announcement. An announcement is final: nothing later can move it.
    """

    LAG, RISE, REARM, QUIET = 8, 3.0, 1.0, 165

    def __init__(self) -> None:
        self.past = [math.nan] * self.LAG
        self.armed, self.last = True, -10 ** 9

    def push(self, n: int, p: float) -> bool:
        rise = p - self.past[n % self.LAG]
        self.past[n % self.LAG] = p
        if rise < self.REARM:
            self.armed = True
        if self.armed and rise >= self.RISE and n - self.last >= self.QUIET:
            self.armed, self.last = False, n
            return True
        return False


class Scripted:
    """Announces at given samples. The scorer uses it to evaluate the baselines at a candidate's own origins."""

    def __init__(self, marks: list[int]) -> None:
        self.marks = set(marks)

    def push(self, n: int, p: float) -> bool:
        return n in self.marks


class Digest:
    """SHA-256 chain over blocks of 1000 samples; independent of chunk sizes and easy to copy."""

    def __init__(self) -> None:
        self.head, self.open = b"\0" * 32, bytearray()

    def push(self, p: float) -> None:
        self.open += np.float64(p).tobytes()
        if len(self.open) == 8000:
            self.head, self.open = hashlib.sha256(self.head + self.open).digest(), bytearray()

    def value(self) -> str:
        return hashlib.sha256(self.head + self.open).hexdigest()


def canonical(x: object) -> bytes:
    return json.dumps(x, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


# --------------------------------------------------------------------------
# Features of an origin; p holds past samples only
# --------------------------------------------------------------------------

def beat_features(p: np.ndarray, marks: list[int]) -> np.ndarray | None:
    """Last interval, the one before, mean, pulse and final pressure of the last beat, mean of the beat before."""
    if len(marks) < 3:
        return None
    a, b, c = marks[-3:]
    last, before = p[b + 1:c + 1], p[a + 1:b + 1]
    return np.array([c - b, b - a, last.mean(), last.max() - last.min(), p[c], before.mean()])


def history_bins(p: np.ndarray, b: int) -> np.ndarray | None:
    return p[b + 1 - SPAN:b + 1].reshape(-1, BIN).mean(axis=1) if b + 1 >= SPAN else None


@dataclass
class Linear:
    """Least squares on standardised columns with an optional ridge."""

    centre: np.ndarray
    scale: np.ndarray
    offset: float
    slope: np.ndarray

    @classmethod
    def fit(cls, x: np.ndarray, y: np.ndarray, ridge: float = 1e-6) -> "Linear":
        centre, scale = x.mean(0), x.std(0)
        scale = np.where(scale > 1e-12, scale, 1.0)
        z, offset = (x - centre) / scale, float(y.mean())
        return cls(centre, scale, offset, np.linalg.solve(z.T @ z + ridge * np.eye(z.shape[1]), z.T @ (y - offset)))

    def __call__(self, x: np.ndarray) -> np.ndarray:
        return self.offset + ((x - self.centre) / self.scale) @ self.slope


@dataclass
class Extrapolator:
    """Pressure of the next 450 samples and length of the next interval, linear in the last beat."""

    centre: np.ndarray
    scale: np.ndarray
    shape: np.ndarray
    slope: np.ndarray          # features x samples
    interval: Linear

    @classmethod
    def fit(cls, x: np.ndarray, future: np.ndarray, x_interval: np.ndarray, interval: np.ndarray) -> "Extrapolator":
        centre, scale = x.mean(0), np.where(x.std(0) > 1e-12, x.std(0), 1.0)
        z, shape = (x - centre) / scale, future.mean(0)
        return cls(centre, scale, shape, np.linalg.solve(z.T @ z + 1.0 * np.eye(z.shape[1]), z.T @ (future - shape)), Linear.fit(x_interval[:, :2], interval, 1.0))

    def __call__(self, x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        x = np.atleast_2d(x)
        return self.shape + ((x - self.centre) / self.scale) @ self.slope, np.clip(np.rint(self.interval(x[:, :2])), SHORTEST, LONGEST).astype(int)


def window_means(path: np.ndarray, length: np.ndarray) -> np.ndarray:
    return np.array([row[:n].mean() for row, n in zip(path, length)])


def store_path(future: np.ndarray, now: np.ndarray, state: np.ndarray, tau: float) -> np.ndarray:
    """State of the store over the coming samples for pressure now at the origin and future after it."""
    d, a, b = lag_weights(tau)
    zi = (d * state + a * now)[:, None]
    return lfilter([b, a], [1, -d], future, axis=1, zi=zi)[0]


@dataclass
class Response:
    """flow = a + G mean(p) + B (mean(p) - mean(z)), G and B not negative."""

    offset: float
    conductance: float
    extra: float
    tau: float | None

    @classmethod
    def fit(cls, mean_p: np.ndarray, mean_z: np.ndarray | None, y: np.ndarray, tau: float | None) -> "Response":
        columns = mean_p[:, None] if mean_z is None else np.stack([mean_p, mean_p - mean_z], axis=1)
        centre = columns.mean(0)
        best, _ = nnls(columns - centre, y - y.mean())
        g, b = float(best[0]), float(best[1]) if mean_z is not None else 0.0
        return cls(float(y.mean() - centre @ best), g, b, tau)

    def __call__(self, mean_p: np.ndarray, mean_z: np.ndarray | None) -> np.ndarray:
        out = self.offset + self.conductance * mean_p
        return out if mean_z is None else out + self.extra * (mean_p - mean_z)


# --------------------------------------------------------------------------
# Calibration
# --------------------------------------------------------------------------

@dataclass
class Calibrated:
    """Everything that is frozen at the cutoff, for one channel and one horizon."""

    baselines: dict
    strong: str
    responses: dict
    scores: dict


@dataclass
class Frozen:
    extrapolator: Extrapolator
    parts: dict = field(default_factory=dict)   # (channel, horizon) -> Calibrated
    digest: str = ""


def _plain(x: object) -> object:
    if isinstance(x, np.ndarray):
        return [float(v).hex() for v in x.ravel()]
    if isinstance(x, (float, np.floating)):
        return float(x).hex()
    if isinstance(x, dict):
        return {str(k): _plain(v) for k, v in x.items()}
    if hasattr(x, "__dict__"):
        return {k: _plain(v) for k, v in vars(x).items() if k != "digest"}
    return x


def calibrate(p: np.ndarray, flow: np.ndarray, marks: list[int], missing: np.ndarray) -> Frozen | str:
    """Fit all models on the training period; a string is the reason why that is impossible.

    Origins whose target window reaches beyond the cutoff are not used. In the folds the
    same rule holds at every fold border, so no validation target overlaps its training data.
    """
    if not np.isfinite(flow).all():
        return "training flow has missing samples"
    end, total = len(p), np.concatenate([np.zeros((2, 1)), np.cumsum(flow, axis=1)], axis=1)
    rows = []
    for i, b in enumerate(marks):
        x, h = beat_features(p, marks[:i + 1]), history_bins(p, b)
        if x is not None and h is not None and i + 1 < len(marks) and b + REACH < end and not missing[max(0, b - SPAN):b + REACH + 1].any():
            rows.append((b, marks[i + 1], x, h))
    if len(rows) < LEAST_ORIGINS:
        return f"only {len(rows)} usable training origins"
    b, e = np.array([r[0] for r in rows]), np.array([r[1] for r in rows])
    x, h = np.array([r[2] for r in rows]), np.array([r[3] for r in rows])
    future = np.array([p[k + 1:k + 1 + REACH] for k in b])
    frozen = Frozen(Extrapolator.fit(x, future, x, (e - b).astype(float)))
    states = {tau: _running_state(p, tau)[b] for tau in TAUS}

    for horizon in HORIZONS:
        stop = e if horizon == "next_event" else b + 300
        target = (total[:, stop + 1] - total[:, b + 1]) / (stop - b)
        folds = []
        for a, z in FOLDS:
            lo, hi = a * end, z * end
            fit, check = np.flatnonzero(np.maximum(stop, b + REACH) < lo), np.flatnonzero((b >= lo) & (stop < hi))
            folds.append((fit, check, Extrapolator.fit(x[fit], future[fit], x[fit], (e - b)[fit].astype(float))))
        everything = np.arange(len(b))
        for c, channel in enumerate(CHANNELS):
            y = target[c]

            def score(make) -> float:
                """Mean squared error over the forward folds; make(fit, check, extrapolator) gives predictions."""
                return float(np.mean(np.concatenate([(make(fit, check, ex) - y[check]) ** 2 for fit, check, ex in folds])))

            def means(rows_: np.ndarray, ex: Extrapolator, kind: str, tau: float | None) -> tuple[np.ndarray, np.ndarray | None]:
                path, length = ex(x[rows_])
                length = length if horizon == "next_event" else np.full(len(rows_), 300)
                if tau is None:
                    return window_means(path, length), None
                state = states[tau][rows_] if kind == "continuous" else p[b[rows_]]
                return window_means(path, length), window_means(store_path(path, p[b[rows_]], state, tau), length)

            def response(kind: str, tau: float | None):
                def make(fit, check, ex):
                    return Response.fit(*means(fit, ex, kind, tau), y[fit], tau)(*means(check, ex, kind, tau))
                return make

            scores = {"mean": score(lambda f, k, _: np.full(len(k), y[f].mean())),
                      "timing": score(lambda f, k, _: Linear.fit(x[f][:, :2], y[f], 1.0)(x[k][:, :2])),
                      "features": score(lambda f, k, _: Linear.fit(x[f], y[f], 1.0)(x[k]))}
            ridge = {r: score(lambda f, k, _, r=r: Linear.fit(h[f], y[f], r)(h[k])) for r in RIDGE}
            chosen = min(RIDGE, key=lambda r: (ridge[r], r))
            scores["history"] = ridge[chosen]
            baselines = {"mean": float(y.mean()), "timing": Linear.fit(x[:, :2], y, 1.0), "features": Linear.fit(x, y, 1.0), "history": Linear.fit(h, y, chosen)}
            responses = {}
            for kind in RESPONSES:
                tried = {tau: score(response(kind, tau)) for tau in ((None,) if kind == "memoryless" else TAUS)}
                tau = min(tried, key=lambda t: (tried[t], t or 0))
                scores[kind] = tried[tau]
                responses[kind] = Response.fit(*means(everything, frozen.extrapolator, kind, tau), y, tau)
            strong = min(BASELINES, key=lambda m: (scores[m], BASELINES.index(m)))
            frozen.parts[channel, horizon] = Calibrated(baselines, strong, responses, scores)
    frozen.digest = hashlib.sha256(canonical(_plain({"extrapolator": frozen.extrapolator, "parts": {f"{c}/{h}": v for (c, h), v in frozen.parts.items()}}))).hexdigest()
    return frozen


def _running_state(p: np.ndarray, tau: float) -> np.ndarray:
    d, a, b = lag_weights(tau)
    return lfilter([b, a], [1, -d], p, zi=[p[0] - b * p[0]])[0]


# --------------------------------------------------------------------------
# Online engine
# --------------------------------------------------------------------------

class Engine:
    """Feed pressure with push(); take sealed records from ledger. Copying the object is a snapshot."""

    def __init__(self, unit: str, training_flow: np.ndarray, cutoff: int = CUTOFF, detector: Detector | Scripted | None = None) -> None:
        if training_flow.shape != (2, cutoff):
            raise ValueError("the training flow must end at the cutoff")
        self.unit, self.flow, self.cutoff = unit, np.array(training_flow), cutoff
        self.n, self.detector, self.digest = -1, detector or Detector(), Digest()
        self.values = np.empty(cutoff + 2048)   # pressure with gaps filled by the last valid sample
        self.gaps = np.zeros(cutoff + 2048, bool)
        self.marks: list[int] = []
        self.model: Frozen | str = "calibration has not ended"
        self.states: dict = {}
        self.ledger: list[dict] = []
        self.seal = hashlib.sha256(canonical({"unit": unit, "cutoff": cutoff})).hexdigest()

    def push(self, pressure: np.ndarray) -> None:
        for p in np.asarray(pressure, dtype=float).tolist():
            self._sample(p)

    def snapshot(self) -> "Engine":
        return copy.deepcopy(self)

    def _sample(self, p: float) -> None:
        self.n += 1
        n = self.n
        if n == len(self.values):
            self.values, self.gaps = np.concatenate([self.values, np.empty(n)]), np.concatenate([self.gaps, np.zeros(n, bool)])
        self.digest.push(p)
        missing = not math.isfinite(p)
        before = self.values[n - 1] if n else 0.0
        self.values[n], self.gaps[n] = (before if missing else p), missing
        now = float(self.values[n])
        for key, (z, (d, a, b)) in self.states.items():
            self.states[key] = d * z + a * before + b * now, (d, a, b)
        announced = self.detector.push(n, p)
        if announced:
            self.marks.append(n)
        if n == self.cutoff - 1:
            self._calibrate()
        elif announced and n >= self.cutoff:
            self._issue(n)

    def _calibrate(self) -> None:
        end = self.cutoff
        self.model = calibrate(self.values[:end].copy(), self.flow, list(self.marks), self.gaps[:end].copy())
        del self.flow
        if isinstance(self.model, Frozen):
            for tau in {part.responses["continuous"].tau for part in self.model.parts.values()}:
                self.states[tau] = float(_running_state(self.values[:end], tau)[-1]), lag_weights(tau)

    def _outlook(self, x: np.ndarray, b: int) -> tuple[np.ndarray, np.ndarray]:
        """Extrapolated pressure after sample b and predicted length of the interval that has begun."""
        return self.model.extrapolator(x)

    def _issue(self, b: int) -> None:
        """One sealed record: everything in it is known at sample b."""
        reason, values = None, {}
        x, h = beat_features(self.values, self.marks), history_bins(self.values, b)
        if isinstance(self.model, str):
            reason = self.model
        elif x is None or h is None:
            reason = "not enough past"
        elif self.gaps[max(0, b - GAP):b + 1].any():
            reason = "missing pressure within the last 300 samples"
        else:
            path, length = self._outlook(x, b)
            now = self.values[b:b + 1]
            for (channel, horizon), part in self.model.parts.items():
                m = length if horizon == "next_event" else np.array([300])
                mean_p, row = window_means(path, m), {}
                row["mean"] = part.baselines["mean"]
                row["timing"] = float(part.baselines["timing"](x[None, :2])[0])
                row["features"] = float(part.baselines["features"](x[None])[0])
                row["history"] = float(part.baselines["history"](h[None])[0])
                row["strong"] = row[part.strong]
                for kind, r in part.responses.items():
                    state = None if r.tau is None else np.array([self.states[r.tau][0]]) if kind == "continuous" else now
                    row[kind] = float(r(mean_p, None if state is None else window_means(store_path(path, now, state, r.tau), m))[0])
                values.setdefault(channel, {})[horizon] = row
        record = {"origin": f"{self.unit}:{len(self.marks) - 1}", "announced": b, "last_input": b, "valid": reason is None, "reason": reason, "values": values,
                  "model": self.model.digest if isinstance(self.model, Frozen) else None, "input": self.digest.value(), "previous": self.seal}
        self.seal = record["seal"] = hashlib.sha256(canonical(record)).hexdigest()
        self.ledger.append(record)


def run(unit: str, pressure: np.ndarray, training_flow: np.ndarray, chunk: int | None = None) -> Engine:
    engine = Engine(unit, training_flow)
    for k in range(0, len(pressure), chunk or max(1, len(pressure))):
        engine.push(pressure[k:k + (chunk or len(pressure))])
    return engine
