"""R5B scorer: turns sealed forecasts and the later truth into a decision.

It sees what no forecaster may see: the flow after the cutoff, the next
announcement and the true beat onsets. It imports no forecaster.

Three statements are kept apart:

    predictive gain     continuous beats the strong baseline by more than MARGIN
    state attribution   continuous beats reset and memoryless, which got the same extrapolated
                        pressure, by more than MARGIN each
    physiology          never decided here: slow sensors imitate a store exactly

The independent unit is the recording. Beats and channels are not independent.
Needs NumPy and SciPy.
"""

from __future__ import annotations

import hashlib
import json
import math

import numpy as np
from scipy import stats

from forecast_cases import CHANNELS, CUTOFF, Unit

HORIZONS = ("next_event", "fixed_300")
MARGIN = 0.05                        # at least 5 % less squared error
LEVEL = 0.95                         # one-sided confidence of the mean skill over units
UNITS = 6                            # units of one study
LEAST_COVERAGE, MOST_FALSE = 0.95, 0.05
EARLY, LATEST, LATE = 10, 80, 40     # an announcement belongs to an onset from 10 before to 80 after it; later than 40 is late
TIE = 1e-9
COMPARISONS = {"predictive_gain": ("continuous", "strong"), "state_vs_reset": ("continuous", "reset"), "state_vs_memoryless": ("continuous", "memoryless")}


def canonical(x: object) -> bytes:
    return json.dumps(x, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def prefix_digests(pressure: np.ndarray, samples: list[int]) -> dict[int, str]:
    """Digest of the pressure up to and including each sample: a SHA-256 chain over blocks of 1000 samples."""
    raw, head, out, wanted = np.asarray(pressure, dtype=np.float64).tobytes(), b"\0" * 32, {}, sorted(set(samples))
    block = 0
    for n in wanted:
        while (block + 1) * 1000 <= n + 1:
            head, block = hashlib.sha256(head + raw[8000 * block:8000 * (block + 1)]).digest(), block + 1
        out[n] = hashlib.sha256(head + raw[8000 * block:8 * (n + 1)]).hexdigest()
    return out


def audit_ledger(ledger: list[dict], unit: str, pressure: np.ndarray, cutoff: int = CUTOFF) -> list[str]:
    """Every formal defect of a ledger; an empty list means that it is well formed.

    This proves order, completeness and the declared input. It cannot prove the absence of
    lookahead; that is the task of the identical-prefix tests.
    """
    faults, seal = [], hashlib.sha256(canonical({"unit": unit, "cutoff": cutoff})).hexdigest()
    digests = prefix_digests(pressure, [r["last_input"] for r in ledger if isinstance(r.get("last_input"), int) and 0 <= r["last_input"] < len(pressure)])
    last, number = cutoff - 1, None
    for i, r in enumerate(ledger):
        body = {k: v for k, v in r.items() if k != "seal"}
        name = r.get("origin", f"record {i}")
        if r.get("previous") != seal or r.get("seal") != hashlib.sha256(canonical(body)).hexdigest():
            faults.append(f"{name}: broken seal")
        seal = r.get("seal")
        if not (isinstance(r["announced"], int) and last < r["announced"] < len(pressure)):
            faults.append(f"{name}: announcement out of order or outside the record")
        if r["last_input"] != r["announced"]:
            faults.append(f"{name}: last input is not the announcement")
        elif digests.get(r["last_input"]) != r["input"]:
            faults.append(f"{name}: input digest does not match the pressure")
        last = r["announced"]
        k = int(name.rsplit(":", 1)[1]) if name.startswith(unit + ":") and name.rsplit(":", 1)[1].isdigit() else None
        if k is None or number is not None and k != number + 1:
            faults.append(f"{name}: origin numbers are not consecutive")
        number = k
        if r["valid"] != (r["reason"] is None):
            faults.append(f"{name}: validity and reason disagree")
        if r["valid"]:
            flat = [v for c in CHANNELS for h in HORIZONS for v in r["values"].get(c, {}).get(h, {"": math.nan}).values()]
            if not all(isinstance(v, (int, float)) and math.isfinite(v) for v in flat):
                faults.append(f"{name}: a valid record lacks a finite value")
        elif r["values"]:
            faults.append(f"{name}: an abstention carries values")
    return faults


def assign(onsets: np.ndarray, announced: list[int]) -> dict[int, int]:
    """Onset number -> announcement number, one to one in time order."""
    pairs, j = {}, 0
    for k, onset in enumerate(onsets):
        while j < len(announced) and announced[j] < onset - EARLY:
            j += 1
        if j < len(announced) and announced[j] <= onset + LATEST:
            pairs[k] = j
            j += 1
    return pairs


def measures(forecast: np.ndarray, truth: np.ndarray) -> dict:
    miss = forecast - truth
    if not len(miss):
        return {"count": 0, "mae": None, "rmse": None, "bias": None, "reason": "no scored origin"}
    return {"count": len(miss), "mae": float(np.abs(miss).mean()), "rmse": float(np.sqrt((miss ** 2).mean())), "bias": float(miss.mean()), "reason": None}


def skill(model: np.ndarray, baseline: np.ndarray, truth: np.ndarray) -> tuple[float | None, str | None]:
    """1 - SSE(model)/SSE(baseline), or None and the reason."""
    if not len(truth):
        return None, "no scored origin"
    a, b = float(((model - truth) ** 2).sum()), float(((baseline - truth) ** 2).sum())
    if not (math.isfinite(a) and math.isfinite(b)):
        return None, "error is not finite"
    if b <= 1e-24 * max(1.0, float((truth ** 2).sum())):
        return None, "the baseline has no error"
    s = 1 - a / b
    return (0.0 if abs(s) < TIE else s), None


def score(unit: Unit, ledger: list[dict], marks: list[int], cutoff: int = CUTOFF, oracle: dict | None = None, comparisons: dict | None = None) -> dict:
    """Result of one unit. marks are all announcements; oracle holds diagnostic values by announcement."""
    comparisons = COMPARISONS if comparisons is None else comparisons
    samples, faults = len(unit.pressure), audit_ledger(ledger, unit.name, unit.pressure, cutoff)
    if [r["announced"] for r in ledger] != [m for m in marks if m >= cutoff]:
        faults.append("ledger and announcements disagree")
    records, following = {r["announced"]: r for r in ledger}, dict(zip(marks[:-1], marks[1:]))
    eligible = [k for k in range(len(unit.onsets) - 1) if unit.onsets[k] >= cutoff and unit.onsets[k + 1] + LATEST < samples]
    pairs = assign(unit.onsets, marks)
    matched = {k: marks[pairs[k]] for k in eligible if k in pairs and marks[pairs[k]] in records}
    last = unit.onsets[eligible[-1] + 1] - EARLY if eligible else samples
    belongs = {marks[j] for j in pairs.values()}
    false = [b for b in records if b not in belongs and b < last]
    total = np.concatenate([np.zeros((2, 1)), np.cumsum(unit.flow, axis=1)], axis=1)
    mean_flow = lambda c, b, e: (total[c, e + 1] - total[c, b + 1]) / (e - b)
    out = {"unit": unit.name, "mechanism": unit.mechanism, "faults": faults, "eligible": len(eligible), "missed": len(eligible) - len(matched), "false": len(false),
           "late": sum(int(marks[pairs[k]] - unit.onsets[k] > LATE) for k in matched), "abstained": sum(not records[b]["valid"] for b in matched.values()), "horizons": {}}
    for horizon in HORIZONS:
        stop = {b: following.get(b) if horizon == "next_event" else b + 300 if b + 300 < samples else None for b in matched.values()}
        used = [b for b in matched.values() if records[b]["valid"] and stop[b] is not None]
        part = {"scored": len(used), "no_outcome": sum(s is None for s in stop.values()), "long_windows": sum(stop[b] - b > 450 for b in used) if horizon == "next_event" else 0,
                "coverage": len(used) / len(eligible) if eligible else None, "channels": {}, "skills": {}}
        for c, channel in enumerate(CHANNELS):
            truth = np.array([mean_flow(c, b, stop[b]) for b in used])
            values = {m: np.array([records[b]["values"][channel][horizon][m] for b in used]) for m in (records[used[0]]["values"][channel][horizon] if used else ())}
            if oracle is not None and used:
                values["oracle"] = np.array([oracle[channel, horizon][b] for b in used])
            row = {"models": {m: measures(v, truth) for m, v in values.items()}, "skills": {}}
            for name, (model, base) in comparisons.items():
                s, reason = skill(values[model], values[base], truth) if model in values and base in values else (None, "model missing")
                row["skills"][name] = {"value": s, "reason": reason}
            part["channels"][channel] = row
        for name in comparisons:
            both = [part["channels"][c]["skills"][name]["value"] for c in CHANNELS]
            part["skills"][name] = None if None in both else float(np.mean(both))
        out["horizons"][horizon] = part
    return out


def lower_bound(values: list[float]) -> float:
    """One-sided 95 % lower limit of the mean over units (Student's t)."""
    v = np.asarray(values, dtype=float)
    return float(v.mean() - stats.t.ppf(LEVEL, len(v) - 1) * v.std(ddof=1) / math.sqrt(len(v)))


def decide(units: list[dict]) -> dict:
    """Decision of one study on the primary horizon. Any gap makes it INVALID, never a success."""
    faults = []
    if len(units) != UNITS:
        faults.append(f"{len(units)} units instead of {UNITS}")
    for u in units:
        part = u["horizons"]["next_event"]
        faults += [f"{u['unit']}: {f}" for f in u["faults"][:3]]
        if part["coverage"] is None or part["coverage"] < LEAST_COVERAGE:
            faults.append(f"{u['unit']}: coverage {part['coverage']}")
        if u["false"] > MOST_FALSE * max(1, u["eligible"]):
            faults.append(f"{u['unit']}: {u['false']} false announcements")
        faults += [f"{u['unit']}: no {name}" for name, s in part["skills"].items() if s is None]
    if faults:
        return {"status": "INVALID", "faults": faults, "predictive_gain": None, "state_attribution": None, "physiology": "NOT_IDENTIFIABLE"}
    bounds = {name: lower_bound([u["horizons"]["next_event"]["skills"][name] for u in units]) for name in COMPARISONS}
    means = {name: float(np.mean([u["horizons"]["next_event"]["skills"][name] for u in units])) for name in COMPARISONS}
    return {"status": "SCORED", "faults": [], "mean_skill": means, "lower_bound": bounds, "predictive_gain": bounds["predictive_gain"] > MARGIN,
            "state_attribution": bounds["state_vs_reset"] > MARGIN and bounds["state_vs_memoryless"] > MARGIN, "physiology": "NOT_IDENTIFIABLE"}
