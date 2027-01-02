"""R5B: synthetic recordings of pressure and two flows with known mechanisms.

A unit is one independent recording at 1 kHz: pressure (mmHg), two flows (mL/s)
and the true onset of every beat, which only the scorer sees. Everything is drawn
from the seed of the unit, so a unit can be rebuilt exactly.

    storage         a vascular store carries state across beats (positive control)
    storage_fast    the same bed with a short time constant; its state fades within a beat
    forcing         slow predictable changes of pressure, flow follows pressure at once
    innovation      the mean flow of a beat changes at random, unrelated to the past
    clock           one constant beat shape, replayed with common timing jitter
    instrument      no store; both sensors respond slowly (see sensor_readings)
    drift           flow follows pressure at once, the resistance drifts
    abrupt          flow follows pressure at once, the resistance jumps after training

instrument obeys the same pressure-to-flow relation as storage, so no method that
sees only the two signals can tell them apart. Independent of hh/. Needs NumPy and
SciPy.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from scipy.signal import lfilter

RATE = 1000                # samples per second
STEP = 1 / RATE
NOMINAL = 120_000          # predeclared nominal length in samples
CUTOFF = NOMINAL // 2      # calibration ends here, whatever the real length is
CHANNELS = ("a", "b")
MECHANISMS = ("storage", "storage_fast", "forcing", "innovation", "clock", "instrument", "drift", "abrupt")


@dataclass(frozen=True)
class Unit:
    """What the recorder gives (pressure, flow) and what only the scorer may see."""

    name: str
    pressure: np.ndarray       # mmHg
    flow: np.ndarray           # shape (2, samples), mL/s
    onsets: np.ndarray         # true beat onsets in samples
    mechanism: str
    truth: dict


def lag_weights(tau: float) -> tuple[float, float, float]:
    """z[n] = d z[n-1] + a x[n-1] + b x[n] is exact for tau z' = x - z and x linear between samples."""
    h = STEP / tau
    d = math.exp(-h)
    gain = -math.expm1(-h)
    b = 1 - gain / h
    return d, gain - b, b


def low_pass(x: np.ndarray, tau: float, start: float | None = None) -> np.ndarray:
    d, a, b = lag_weights(tau)
    first = x[0] if start is None else start
    return lfilter([b, a], [1, -d], x, zi=[first - b * x[0]])[0]


def lead_lag(x: np.ndarray, lead: float, lag: float) -> np.ndarray:
    """(1 + s lead)/(1 + s lag): the shape of the flow of a three-element bed for a pressure x."""
    return lead / lag * x + (1 - lead / lag) * low_pass(x, lag)


def sensor_readings(pressure: np.ndarray, conductance: float, lead: float, lag: float) -> tuple[np.ndarray, np.ndarray]:
    """Readings of a bed without a store; the pressure sensor lags by lead, the flow sensor by lag.

    m = p/(1 + s lead) and q = G p/(1 + s lag), hence q = G (1 + s lead)/(1 + s lag) m.
    That is the relation between pressure and flow of a bed with a store driven by m.
    """
    return low_pass(pressure, lead), conductance * low_pass(pressure, lag)


def beat_clock(rng: np.random.Generator, samples: int) -> np.ndarray:
    """Onsets with a mean period near 300 ms, respiratory and slow variation and a random part."""
    period, breath = rng.uniform(270, 330), rng.uniform(0.7, 1.1)
    onsets, slow = [int(rng.integers(40, 300))], 0.0
    while onsets[-1] < samples + 700:
        slow = 0.9 * slow + 2.0 * rng.normal()
        length = period + 6 * math.sin(2 * math.pi * breath * onsets[-1] * STEP) + slow + 4 * rng.normal()
        onsets.append(onsets[-1] + int(np.clip(round(length), 200, 450)))
    return np.array(onsets)


def pulse(phase: np.ndarray) -> np.ndarray:
    """One beat between 0 and 1: fast rise, slower fall, a small second wave."""
    rise = np.clip(phase / 0.12, 0, 1)
    fall = np.exp(-np.clip(phase - 0.12, 0, None) / 0.42)
    return (3 * rise ** 2 - 2 * rise ** 3) * fall + 0.07 * np.exp(-((phase - 0.5) / 0.06) ** 2)


def replay(onsets: np.ndarray, samples: int, sizes: np.ndarray, delay: float = 0.0) -> np.ndarray:
    """Sum of pulses started at the onsets, including the tails of the two beats before."""
    n = np.arange(samples)
    k = np.searchsorted(onsets, n, side="right") - 1
    typical, out = float(np.median(np.diff(onsets))), np.zeros(samples)
    for back in range(3):
        j = k - back
        good = j >= 0
        phase = (n[good] - onsets[j[good]]) / typical - delay
        out[good] += sizes[j[good]] * np.where(phase >= 0, pulse(np.maximum(phase, 0)), 0)
    return out


def coloured(rng: np.random.Generator, samples: int, hold: float, channels: int | None = None) -> np.ndarray:
    """Gaussian noise of unit variance with correlation time hold (s)."""
    d = math.exp(-STEP / hold)
    lead_in = int(6 * hold * RATE)
    shape = samples + lead_in if channels is None else (channels, samples + lead_in)
    return lfilter([math.sqrt(1 - d * d)], [1, -d], rng.normal(size=shape))[..., lead_in:]


def make(name: str, mechanism: str, seed: int, samples: int = NOMINAL, noise: float | None = None, lag: float | None = None) -> Unit:
    """One unit. Its first samples do not depend on how many are asked for.

    noise (relative flow noise) and lag (time constant of the store, s) replace the drawn values.
    """
    if mechanism not in MECHANISMS:
        raise ValueError(f"unknown mechanism {mechanism}")
    full, fixed_lag = NOMINAL + 30_000, lag
    if samples > full:
        raise ValueError("a unit has at most 150,000 samples")
    clock, wave, bed, sensor = [np.random.default_rng(s) for s in np.random.SeedSequence([seed, MECHANISMS.index(mechanism)]).spawn(4)]
    onsets, n = beat_clock(clock, full), np.arange(full)
    conductance = bed.uniform(0.010, 0.016, size=2)             # mL/s per mmHg
    floor = bed.uniform(0, 15, size=2)                           # pressure at which flow stops
    level = float(bed.uniform(0.01, 0.03)) if noise is None else noise
    truth: dict = {"conductance": conductance.tolist(), "floor_mmhg": floor.tolist(), "noise": level}

    if mechanism == "clock":
        ones = np.ones(len(onsets))
        p = wave.uniform(62, 78) + wave.uniform(24, 34) * replay(onsets, full, ones)
        q = np.array([conductance[c] * 60 + bed.uniform(0.3, 0.7) * replay(onsets, full, ones, 0.03) for c in range(2)])
    else:
        slow = mechanism in ("forcing", "drift", "abrupt")
        wander, hold = (1.0, 1.0) if slow else (bed.uniform(4, 7), bed.uniform(0.8, 1.6))
        breath = wave.uniform(4, 7) if slow else wave.uniform(0.5, 1.5)
        sizes = wave.uniform(24, 34) * (1 + 0.04 * wave.normal(size=len(onsets)))
        p = (wave.uniform(62, 78) + replay(onsets, full, sizes) + wander * low_pass(coloured(wave, full, hold), 0.03)
             + breath * np.sin(2 * math.pi * wave.uniform(0.2, 0.35) * n * STEP + wave.uniform(0, 2 * math.pi)))
        q = conductance[:, None] * (p - floor[:, None])
        if mechanism in ("storage", "storage_fast", "instrument"):
            # instrument: p is the reading of the slow pressure sensor, shared by both channels.
            lag = bed.uniform(0.015, 0.030, size=2) if mechanism == "storage_fast" else bed.uniform(0.9, 1.8, size=2)
            if fixed_lag is not None:
                lag = np.full(2, fixed_lag)
            lead = lag * bed.uniform(2.5, 4.0, size=2)
            if mechanism == "instrument":
                lag, lead = lag[[0, 0]], lead[[0, 0]]
            truth.update(lag_s=lag.tolist(), lead_s=lead.tolist())
            q = np.array([conductance[c] * (lead_lag(p, lead[c], lag[c]) - floor[c]) for c in range(2)])
        elif mechanism == "innovation":
            beat = np.searchsorted(onsets, n, side="right")
            steady = conductance * (p.mean() - floor)
            jumps = 1 + 0.06 * bed.normal(size=(2, len(onsets) + 1))
            q = steady[:, None] * jumps[:, beat] + 0.5 * conductance[:, None] * (p - low_pass(p, 0.3))
        elif mechanism == "drift":
            walk = 0.012 * np.cumsum(bed.normal(size=(2, full // 1000 + 2)), axis=1)
            q = q * np.array([1 + np.interp(n, 1000 * np.arange(walk.shape[1]), w) for w in walk])
        elif mechanism == "abrupt":
            at, size = int(bed.integers(CUTOFF + 10_000, NOMINAL - 20_000)), float(bed.choice([-1, 1]) * bed.uniform(0.12, 0.25))
            q = q * np.where(n >= at, 1 + size, 1)
            truth.update(change_at=at, change=size)

    q = q + level * np.abs(q.mean(axis=1, keepdims=True)) * coloured(sensor, full, 0.012, 2)
    p = p + 0.15 * sensor.normal(size=full)
    return Unit(name, p[:samples].copy(), q[:, :samples].copy(), onsets[onsets < samples], mechanism, truth)


# --------------------------------------------------------------------------
# The prescribed stress sequence for beat detectors
# --------------------------------------------------------------------------

def stress_sequence(extra_pulse: bool = False, append: int = 0) -> np.ndarray:
    """12,450 samples at 80 mmHg with 6 mmHg pulses centred at 200 + 300 k, optionally a 10 mmHg pulse at 6,300.

    A pulse rises linearly over the eight samples centred on the event and falls linearly over forty.
    """
    samples = 12_450 + append
    n, p = np.arange(samples), np.full(samples, 80.0)
    for centre, height in [(c, 6.0) for c in range(200, samples, 300)] + ([(6_300, 10.0)] if extra_pulse else []):
        p += height * np.where(n <= centre + 4, np.clip((n - centre + 4) / 8, 0, 1), np.clip(1 - (n - centre - 4) / 40, 0, 1))
    return p
