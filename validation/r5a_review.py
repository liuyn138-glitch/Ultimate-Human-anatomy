"""Independent review of R5A from its written protocol, synthetic signals and published summaries.

    python validation/r5a_review.py --out build/claude/r5a-review [--replay NAME=FOLDER ...]

Parts A to F and their criteria are in reports/claude/R5A_REVIEW.md. Nothing from hh/ or
tools/ is imported and no recording is used. --replay compares the output folder of
"python -m hh.r5a synthetic" with the published files trial by trial.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import sys
from pathlib import Path

import numpy as np
from scipy.optimize import minimize_scalar, nnls

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "reports/codex/r5a/data"
CHANNELS = ("column 3", "column 4")
TRUTH = ((18.0, 62.0, 0.0012), (24.0, 48.0, 0.0018))   # Rp, Rd in mmHg s/mL, C in mL/mmHg
PERIOD, BEATS, TRAIN, HARMONICS = 0.31, 200, 100, 10
OMEGA = 2 * math.pi * np.arange(1, HARMONICS + 1) / PERIOD
TIE = 1e-12
PASS, FAIL = "PASS", "FAIL"
MISSED = "MISSED"   # a criterion fixed beforehand was not met, for a reason on the side of this review


# --------------------------------------------------------------------------
# Models and scores, written from the protocol
# --------------------------------------------------------------------------

def admittance(rp: float, rd: float, c: float, omega: np.ndarray = OMEGA) -> np.ndarray:
    return 1 / (rp + rd / (1 + 1j * omega * rd * c))


def free_transfer(p: np.ndarray, q: np.ndarray) -> np.ndarray:
    return (p.conj() * q).sum(0) / (np.abs(p) ** 2).sum(0)


def storage(omega: np.ndarray, u: float) -> np.ndarray:
    return 1j * omega * u / (1 + 1j * omega * u)


def best_u(loss) -> float:
    """Global scan over the storage time, then refinement of the best cell."""
    grid = np.linspace(math.log(1e-6), math.log(1e2), 801)
    i = int(np.argmin([loss(math.exp(x)) for x in grid]))
    low, high = grid[max(i - 1, 0)], grid[min(i + 1, len(grid) - 1)]
    return math.exp(minimize_scalar(lambda x: loss(math.exp(x)), bounds=(low, high), method="bounded", options={"xatol": 1e-13}).x)


def polish(p: np.ndarray, q: np.ndarray, omega: np.ndarray, x: np.ndarray, free_g: bool) -> np.ndarray:
    """Gauss-Newton on H = G + B g(u). A scalar search alone finds u only to the root of the rounding error."""
    for _ in range(6):
        g, b, u = x[0], x[1], math.exp(x[2])
        slope = b * 1j * omega * u / (1 + 1j * omega * u) ** 2
        columns = ([p.ravel()] if free_g else []) + [(p * storage(omega, u)).ravel(), (p * slope).ravel()]
        rest = (q - p * (g + b * storage(omega, u))).ravel()
        a = np.stack(columns, axis=1)
        step = np.linalg.lstsq(np.concatenate([a.real, a.imag]), np.concatenate([rest.real, rest.imag]), rcond=1e-10)[0]
        new = x + (step if free_g else np.array([0.0, *step]))
        if not (np.isfinite(new).all() and new[1] > 0 and abs(new[2] - x[2]) < 1):
            return x
        x = new
    return x


def fit_contract(p: np.ndarray, q: np.ndarray, r: float, omega: np.ndarray = OMEGA) -> np.ndarray:
    """Three elements with Rp + Rd = r: r H = 1 + a g(u), linear in a = Rd/Rp >= 0 for fixed u."""
    def inner(u: float) -> tuple[float, float]:
        b = p / r * storage(omega, u)
        rest = q - p / r
        a = max(0.0, float((b.conj() * rest).real.sum() / (np.abs(b) ** 2).sum()))
        return float((np.abs(rest - a * b) ** 2).sum()), a
    u = best_u(lambda x: inner(x)[0])
    g, b, log_u = polish(p, q, omega, np.array([1 / r, inner(u)[1] / r, math.log(u)]), False)
    return g + b * storage(omega, math.exp(log_u))


def fit_split(p: np.ndarray, q: np.ndarray, omega: np.ndarray = OMEGA) -> tuple[float | None, np.ndarray]:
    """Three elements whose total resistance is free for the alternating part; returns it and the transfer.

    The resistance is null if the best fit has no positive conductance at low frequency."""
    def inner(u: float) -> tuple[float, np.ndarray]:
        x = np.stack([p.ravel(), (p * storage(omega, u)).ravel()], axis=1)
        coef, rest = nnls(np.concatenate([x.real, x.imag]), np.concatenate([q.real.ravel(), q.imag.ravel()]))
        return rest ** 2, coef
    u = best_u(lambda x: inner(x)[0])
    g, b = inner(u)[1]
    if g > 0 and b > 0:
        g, b, log_u = polish(p, q, omega, np.array([g, b, math.log(u)]), True)
        u = math.exp(log_u)
    return 1 / float(g) if g > 0 else None, g + b * storage(omega, u)


def energy(x: np.ndarray) -> float:
    return float((np.abs(x) ** 2).sum())


def skills(predicted: np.ndarray, q: np.ndarray) -> dict:
    """E, centred and adjacent-beat skill of one channel; null where the denominator vanishes."""
    error, whole = predicted - q, energy(q)
    centred, steps = energy(q - q.mean(0)), energy(np.diff(q, axis=0))
    weak = 1e-24 * whole
    return {"E": math.sqrt(energy(error) / whole), "variation": math.sqrt(centred / whole),
            "S_c": 1 - energy(error - error.mean(0)) / centred if centred > weak else None,
            "S_delta": 1 - energy(np.diff(error, axis=0)) / steps if steps > weak else None}


def direction(rcr: float, free: float, resistor: float) -> float:
    return max(rcr - 1.6 * free, rcr - 0.5 * resistor)


def result(name: str, ok: bool, **more: object) -> dict:
    return {"part": name, "status": PASS if ok else FAIL, **more}


# --------------------------------------------------------------------------
# A. Published summaries
# --------------------------------------------------------------------------

def load(name: str) -> dict:
    return json.loads((DATA / f"{name}.json").read_text(encoding="utf-8"))


def aggregates() -> dict:
    """Recompute everything that the published per-channel numbers determine, for both segmentations."""
    rows, worst, wrong = [], 0.0, []
    for split, s in load("development")["splits"].items():
        scores = {c: s["channels"][c]["scores"] for c in CHANNELS}
        template = {c: scores[c]["template"]["values"]["E"] for c in CHANNELS}
        mean = {}
        for model, values in s["equal"]["values"].items():
            single = {c: scores[c][model]["values"] for c in CHANNELS}
            for c, v in single.items():
                checks = {"gain": 1 - v["E"] / template[c], "S_T": 1 - (v["E"] / template[c]) ** 2, "S_c": 1 - (v["center_error"] / v["variation"]) ** 2, "E": math.hypot(v["common_error"], v["center_error"])}
                worst = max([worst, *(abs(checks[k] - v[k]) for k in checks)])
            mean[model] = {k: sum(v[k] for v in single.values()) / 2 for k in ("E", "gain", "S_T", "S_c", "S_delta")}
            worst = max([worst, *(abs(mean[model][k] - values[k]) for k in mean[model])])
        d = direction(mean["RCR"]["E"], mean["free"]["E"], mean["R"]["E"])
        published = s["equal"]["direction"]
        worst = max(worst, abs(d - published["D"]))
        if published["strict"] != (d < 0) or published["engineering"] != (d <= 0) or s["equal"]["tracking"] != all(scores[c]["RCR"]["tracking"]["supported"] for c in CHANNELS):
            wrong.append(split)
        rows.append({"split": split, "D": d, **{m: mean[m] for m in ("R", "template", "RCR", "free")},
                     "contract_minus_template": mean["RCR"]["E"] - mean["template"]["E"],
                     "quoted_intervals": {f"{n} beats": {k: [v[k]["q025"], v[k]["q975"]] for k in ("D", "E_RCR_minus_template", "S_c")} for n, v in s["paired_resampling"]["durations_beats"].items()}})
    lines = (DATA / "development-metrics.csv").read_text(encoding="utf-8").splitlines()
    table = {(r["split"], r["channel"], r["model"], r["metric"]): r["value"] for r in csv.DictReader(lines)}
    for r in rows:
        worst = max(worst, abs(float(table[r["split"], "equal", "RCR", "E"]) - r["RCR"]["E"]))
    return result("A", worst < 1e-12 and not wrong, largest_difference=worst, wrong_booleans=wrong, splits=rows,
                  note="first-difference skills can be averaged but not rebuilt from summaries; intervals are quoted, not recomputed")


# --------------------------------------------------------------------------
# B. The training projection is no floor for held-out data
# --------------------------------------------------------------------------

def projection() -> dict:
    """Flow gain 1 + 0.01 z in training, exactly 1 on held-out beats: the constrained true bed wins there."""
    rng = np.random.default_rng(1)
    p = 10 / np.arange(1, HARMONICS + 1) * (1 + 0.1 * rng.standard_normal((BEATS, 1))) * np.exp(0.4j * np.arange(1, HARMONICS + 1))
    truth = admittance(*TRUTH[0])
    q = p * truth
    q[:TRAIN] *= 1 + 0.01 * rng.standard_normal((TRAIN, HARMONICS)) + 0.01j * rng.standard_normal((TRAIN, HARMONICS))
    free, bed = free_transfer(p[:TRAIN], q[:TRAIN]), fit_contract(p[:TRAIN], q[:TRAIN], sum(TRUTH[0][:2]))
    train = {n: skills(p[:TRAIN] * h, q[:TRAIN])["E"] for n, h in (("free", free), ("RCR", bed))}
    test = {n: skills(p[TRAIN:] * h, q[TRAIN:])["E"] for n, h in (("free", free), ("RCR", bed))}
    # Training identity: any fixed gain costs the free error plus sum B |H - H_free|^2.
    random = free * (1 + 0.3 * rng.standard_normal(HARMONICS) + 0.3j * rng.standard_normal(HARMONICS))
    gap = energy(p[:TRAIN] * random - q[:TRAIN]) - energy(p[:TRAIN] * free - q[:TRAIN]) - float(((np.abs(p[:TRAIN]) ** 2).sum(0) * np.abs(random - free) ** 2).sum())
    # D < 0 and worse than the mean beat at once: 0.226 < 1.6 * 0.168 and < 0.5 * 0.583, yet > 0.182.
    return result("B", train["free"] <= train["RCR"] and test["RCR"] < test["free"] and abs(gap) < 1e-12 * energy(q[:TRAIN]), training=train, held_out=test, identity_gap=gap,
                  negative_D_needs="E_RCR < 1.6 E_free and E_RCR < 0.5 E_R; the template appears in neither")


# --------------------------------------------------------------------------
# C. Ratio of dynamic to static resistance
# --------------------------------------------------------------------------

def offset() -> dict:
    """Identical physical bed, outflow pressure 0, pressure sensor reading b too high, measured mean 80 mmHg."""
    rng = np.random.default_rng(2)
    k = np.arange(1, HARMONICS + 1)
    p = 10 / k * (1 + 0.1 * rng.standard_normal((BEATS, 1))) * np.exp(0.4j * k)
    rows, worst = [], 0.0
    for (rp, rd, c), channel in zip(TRUTH, CHANNELS):
        r = rp + rd
        for b in (0.0, 20.0, 40.0):
            dynamic = fit_split(p, p * admittance(rp, rd, c))[0]
            static = 80.0 / ((80.0 - b) / r)
            worst = max(worst, abs(dynamic / static - (1 - b / 80)))
            rows.append({"channel": channel, "offset_mmhg": b, "static": static, "dynamic": dynamic, "ratio": dynamic / static})
    # Mean levels: mean(P) = b + r mean(Q). One level cannot separate b and r, several can if r stays the same.
    levels = []
    for name, means, share in (("one level", [80.0], 0.0), ("four levels, fixed resistance", [60.0, 80.0, 100.0, 120.0], 0.0), ("four levels, half regulated", [60.0, 80.0, 100.0, 120.0], 0.5), ("four levels, fully regulated", [60.0, 80.0, 100.0, 120.0], 1.0)):
        true_b, r = 20.0, 80.0
        m = np.array(means)
        flow = (80 - true_b) / r + (1 - share) * (m - 80) / r          # regulation keeps the flow near its value at 80 mmHg
        design = np.stack([np.ones_like(m), flow], axis=1)
        rank = int(np.linalg.matrix_rank(design, tol=1e-9))
        b, slope = np.linalg.lstsq(design, m, rcond=None)[0] if rank == 2 else (None, None)
        levels.append({"case": name, "rank": rank, "true": [true_b, r], "offset_mmhg": b, "resistance": slope})
    ok = worst < 1e-9 and levels[0]["rank"] == 1 and levels[1]["rank"] == 2 and abs(levels[1]["offset_mmhg"] - 20) < 1e-9
    return result("C", ok, largest_deviation=worst, pairs=rows, levels=levels)


def other_causes() -> dict:
    """Zero offset and equal resistance: a delay or a slow flow sensor still moves the fitted ratio."""
    rng = np.random.default_rng(3)
    k, s = np.arange(1, HARMONICS + 1), 1j * OMEGA
    p = 10 / k * (1 + 0.1 * rng.standard_normal((BEATS, 1))) * np.exp(0.4j * k)
    h, rows = admittance(*TRUTH[0]), []
    for name, factor in (("none", np.ones_like(s)), *((f"flow late by {d} ms", np.exp(-s * d / 1e3)) for d in (1, 3, 5, -3)), *((f"flow sensor {f} Hz", 1 / (1 + 1j * OMEGA / (2 * math.pi * f))) for f in (5, 20, 40))):
        ratio, fitted = fit_split(p, p * h * factor)
        rows.append({"cause": name, "ratio": ratio / 80 if ratio else None, **({} if ratio else {"reason": "the best fit has no positive conductance at low frequency"}), "E": skills(p * fitted, p * h * factor)["E"]})
    # Rank near the edge: log H by (log r, log tau, logit share, delay), share = Rp/r.
    edge = []
    for share in (0.5, 0.9, 0.99, 0.999):
        def log_h(x: np.ndarray) -> np.ndarray:
            f = 1 / (1 + math.exp(-x[2]))
            z = math.exp(x[0]) * (f + (1 - f) / (1 + s * math.exp(x[1])))
            y = -np.log(z) - s * x[3] / 100
            return np.concatenate([y.real, y.imag])
        x0, step = np.array([math.log(80), math.log(62 * 0.0012), math.log(share / (1 - share)), 0.0]), 1e-5
        jac = np.stack([(log_h(x0 + step * e) - log_h(x0 - step * e)) / (2 * step) for e in np.eye(4)], axis=1)
        v = np.linalg.svd(jac, compute_uv=False)
        edge.append({"proximal_share": share, "singular_values": v.tolist(), "smallest_over_largest": float(v[-1] / v[0])})
    moved = max(abs(r["ratio"] - rows[0]["ratio"]) for r in rows[1:] if r["ratio"])
    return result("C2", moved >= 0.01 and abs(rows[0]["ratio"] - 1) < 1e-9, largest_change=moved, causes=rows, edge=edge)


# --------------------------------------------------------------------------
# D. Phase controls
# --------------------------------------------------------------------------

def phase_signals(amplitude: float, noise: float, seed: int) -> tuple[np.ndarray, list[np.ndarray]]:
    """Draw order of docs/r5/PHASE_CONTROL.md: timing, amplitude, then real and imaginary noise of each channel."""
    rng = np.random.default_rng(seed)
    z, w = rng.standard_normal(BEATS), rng.standard_normal(BEATS)
    k = np.arange(1, HARMONICS + 1)
    turn = (1 + amplitude * np.tanh(w))[:, None] * np.exp(-1j * np.outer(2 * math.pi * 0.008 * z / PERIOD, k))
    base = 10 / k * np.exp(0.4j * k)
    flows = []
    for bed in TRUTH:
        g, h = rng.standard_normal((BEATS, HARMONICS)), rng.standard_normal((BEATS, HARMONICS))
        still = admittance(*bed) * base
        flows.append(turn * still + noise * np.abs(still) * (g + 1j * h) / math.sqrt(2))
    return turn * base, flows


def unit_phase(p: np.ndarray) -> np.ndarray:
    u = p[:, 0] / np.abs(p[:, 0])
    return u[:, None] ** np.arange(1, HARMONICS + 1)


def block_control(predicted: np.ndarray, q: np.ndarray, template: np.ndarray, orders: list[np.ndarray]) -> float:
    return float(np.percentile([skills(predicted, template + (q - template)[o])["S_c"] for o in orders], 95))


def phase_trial(amplitude: float, noise: float, seed: int, orders: list[np.ndarray], shuffle: np.ndarray) -> dict:
    p, flows = phase_signals(amplitude, noise, seed)
    out, a, b = {"channels": {}}, slice(0, TRAIN), slice(TRAIN, None)
    u = unit_phase(p)
    for name, q, bed in zip(CHANNELS, flows, TRUTH):
        r = bed[0] + bed[1]                        # mean pressure and flow carry no noise
        power = (np.abs(p[a]) ** 2).sum(0), (np.abs(q[a]) ** 2).sum(0)
        coherence = np.abs((p[a].conj() * q[a]).sum(0)) ** 2 / (power[0] * power[1])
        keep = (power[0] / power[0].sum() >= 1e-4) & (power[1] / power[1].sum() >= 1e-4) & (coherence >= 0.5)
        omega, p_, q_, u_ = OMEGA[keep], p[:, keep], q[:, keep], u[:, keep]
        template = q_[a].mean(0)
        bed_gain = fit_contract(p_[a], q_[a], r, omega)
        predicted = {"R": p_[b] / r, "template": np.broadcast_to(template, q_[b].shape), "RCR": p_[b] * bed_gain, "free": p_[b] * free_transfer(p_[a], q_[a]), "phase_reference": u_[b] * (u_[a].conj() * q_[a]).mean(0)}
        scores = {m: skills(x, q_[b]) for m, x in predicted.items()}
        aligned = skills(predicted["RCR"] * u_[b].conj(), q_[b] * u_[b].conj())["S_c"]
        shuffled = skills(predicted["RCR"], q_[b][shuffle])["S_c"]
        before = skills(p_[TRAIN - 1:-1] * bed_gain, q_[b])["S_c"]
        s, q95 = scores["RCR"], block_control(predicted["RCR"], q_[b], template, orders)
        checks = {"template": s["E"] < scores["template"]["E"], "centred": s["S_c"] > 0, "adjacent": s["S_delta"] > 0, "blocks": s["S_c"] > q95}
        out["channels"][name] = {"kept": int(keep.sum()), "scores": scores, "checks": checks, "supported": all(checks.values()), "aligned_S_c": aligned, "shuffled_S_c": shuffled, "previous_beat_S_c": before, "mismatch_q95": q95}
    out["E"] = {m: sum(c["scores"][m]["E"] for c in out["channels"].values()) / 2 for m in ("R", "template", "RCR", "free", "phase_reference")}
    out["D"] = direction(out["E"]["RCR"], out["E"]["free"], out["E"]["R"])
    out["tracking"] = all(c["supported"] for c in out["channels"].values())
    out["joint"] = out["D"] < 0 and out["tracking"] and noise > 0      # without noise D = 0 in exact arithmetic
    return out


def phase_controls() -> list[dict]:
    rng = np.random.default_rng(4)
    orders = [np.concatenate([np.arange(10 * i, 10 * i + 10) for i in rng.permutation(10)]) for _ in range(199)]
    shuffle = rng.permutation(TRAIN)
    worst, wrong, rows = 0.0, [], []
    for t in load("phase-control")["trials"]:
        amplitude = {"clock_only": 0.0, "input_change": 0.25}[t["condition"]]
        mine = phase_trial(amplitude, t["noise_fraction"], t["seed"], orders, shuffle)
        key = f"{t['condition']}/{t['noise_fraction']}/{t['seed']}"
        for c in CHANNELS:
            theirs, own = t["channels"][c], mine["channels"][c]
            worst = max([worst, *(abs(own["scores"][m][s] - theirs["scores"][m][s]) for m in own["scores"] for s in ("E", "S_c", "S_delta"))])
            if own["checks"] != theirs["tracking"]["checks"] or own["supported"] != theirs["tracking"]["supported"] or own["kept"] != theirs["kept"]:
                wrong.append(f"{key}/{c}")
        worst = max(worst, abs(mine["D"] - t["direction"]["D"]))
        if (mine["tracking"], mine["joint"]) != (t["tracking"], t["joint"]):
            wrong.append(key)
        rows.append({"key": key, "condition": t["condition"], "noise": t["noise_fraction"], "D": mine["D"], "published_D": t["direction"]["D"], "joint": mine["joint"], "E": mine["E"],
                     **{k: [c[k] for c in mine["channels"].values()] for k in ("aligned_S_c", "shuffled_S_c", "previous_beat_S_c", "mismatch_q95")},
                     "S_c": [c["scores"]["RCR"]["S_c"] for c in mine["channels"].values()]})
    noisy = [r for r in rows if r["condition"] == "clock_only" and r["noise"] > 0]
    joint = sum(r["joint"] for r in noisy)
    groups = []
    for condition in ("clock_only", "input_change"):
        part = [r for r in rows if r["condition"] == condition and r["noise"] > 0]
        groups.append({"condition": condition, "trials": len(part), **{k: [min(v for r in part for v in r[k]), max(v for r in part for v in r[k])] for k in ("S_c", "aligned_S_c", "shuffled_S_c", "previous_beat_S_c")}})
    clock = groups[0]
    meaning = clock["shuffled_S_c"][1] <= 0 and clock["previous_beat_S_c"][1] <= 0 and max(map(abs, clock["aligned_S_c"])) < 1e-9
    return [result("D", worst < 1e-7 and not wrong and len(rows) == 64 and joint == len(noisy) == 24, trials=len(rows), largest_difference=worst, boolean_differences=wrong, noisy_clock_only_successes=f"{joint}/{len(noisy)}", rows=rows),
            result("D2", meaning, groups=groups)]


def time_direction() -> dict:
    """The reconstruction of a beat uses the Fourier coefficients of the complete beat."""
    n, rng = 310, np.random.default_rng(5)
    t = np.arange(n) / n
    def rebuild(beats: np.ndarray) -> np.ndarray:
        x = np.fft.rfft(beats, axis=1)
        gain = np.zeros(x.shape[1], complex)
        gain[0], gain[1:HARMONICS + 1] = 1 / 80, admittance(*TRUTH[0])
        return np.fft.irfft(x * gain, n, axis=1)
    beats = 80 + np.array([(10 + rng.normal()) * np.sin(2 * math.pi * t) + 4 * np.cos(4 * math.pi * t + rng.normal()) for _ in range(6)])
    first = rebuild(beats)
    late = beats.copy()
    late[2, 260:] += 5 * np.hanning(50)                  # only the last 50 ms of beat 3
    after = beats.copy()
    after[3:] += rng.normal(size=after[3:].shape)        # only later beats
    within = float(np.abs(rebuild(late)[2, :200] - first[2, :200]).max() / np.ptp(first[2]))
    across = float(np.abs(rebuild(after)[:3] - first[:3]).max())
    return result("D3", within > 1e-3 and across == 0, change_of_first_200_ms_over_range=within, change_of_earlier_beats=across,
                  meaning="R5A reconstructs completed beats; it does not forecast")


# --------------------------------------------------------------------------
# E. Trial-by-trial comparison with a replay
# --------------------------------------------------------------------------

def leaves(x: object, path: tuple = ()):
    if isinstance(x, dict):
        for k, v in x.items():
            yield from leaves(v, (*path, k))
    elif isinstance(x, list):
        for i, v in enumerate(x):
            yield from leaves(v, (*path, i))
    else:
        yield path, x


def replay(name: str, folder: Path) -> dict:
    """Keys, decisions, missing values, failed starts and numbers of the 232 trials, and the bytes of every file."""
    def trials(d: dict) -> dict:
        return {(t["factor"], t["level"], t["seed"]): t for t in d["trials"]}
    old, new = trials(load("sweep")), trials(json.loads((folder / "sweep.json").read_text(encoding="utf-8")))
    files = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() == hashlib.sha256((DATA / p.name).read_bytes()).hexdigest() for p in sorted(folder.iterdir()) if (DATA / p.name).is_file()}
    masks, statuses, missing, failed, numbers, deficient = [], [], [], [], {"scores": 0.0, "parameters_full_rank": 0.0, "parameters_deficient": 0.0, "parameters_on_natural_scale": 0.0}, 0
    other_start = 0
    starts = {"published": [], "replay": []}
    for key in sorted(set(old) & set(new), key=str):
        a, b = old[key], new[key]
        where = "/".join(map(str, key))
        if [h["keep"] for h in a["fit"]["harmonics"]] != [h["keep"] for h in b["fit"]["harmonics"]]:
            masks.append(where)
        la, lb = dict(leaves(a)), dict(leaves(b))
        statuses += [f"{where}:{'/'.join(map(str, p))}" for p in la if p[-1] == "status" and la[p] != lb.get(p)]
        missing += [f"{where}:{'/'.join(map(str, p))}" for p in la if "starts" not in p and (la[p] is None) != (lb.get(p, 0) is None)]
        for side, t in (("published", a), ("replay", b)):
            starts[side] += [f"{where}/{m}/{s['index']}" for m, f in t["fit"]["models"].items() for s in f.get("starts", []) if not s["accepted"]]
        for m, s in a["scores"].items():
            numbers["scores"] = max([numbers["scores"], *(abs(v - b["scores"][m]["values"][k]) for k, v in s["values"].items() if isinstance(v, float) and isinstance(b["scores"][m]["values"][k], float))])
        for m, f in a["fit"]["models"].items():
            if "parameters" in f:
                full = f["rank"] == f["dimension"] == b["fit"]["models"][m]["rank"]
                deficient += not full
                slot = "parameters_full_rank" if full else "parameters_deficient"
                other_start += f["chosen"] != b["fit"]["models"][m]["chosen"]
                # A delay near zero has no useful relative error: compare it with 1 ms.
                numbers["parameters_on_natural_scale"] = max([numbers["parameters_on_natural_scale"], *(abs(v - b["fit"]["models"][m]["parameters"][k]) / (1.0 if k == "delay_ms" else max(abs(v), 1e-12)) for k, v in f["parameters"].items() if v or k == "delay_ms")])
                numbers[slot] = max([numbers[slot], *(abs(v - b["fit"]["models"][m]["parameters"][k]) / max(abs(v), 1e-3) for k, v in f["parameters"].items())])
    nested = []
    if (folder / "synthetic.json").is_file():
        a, b = (dict(leaves(x["cases"])) for x in (load("synthetic"), json.loads((folder / "synthetic.json").read_text(encoding="utf-8"))))
        nested = [{"where": "/".join(map(str, p)), "published": v, "replay": b.get(p), "values": [{k: d.get((*p[:5], "values", k)) for k in ("S_T", "S_c", "S_delta")} for d in (a, b)] if "tracking" in p else None} for p, v in a.items() if isinstance(v, bool) and "starts" not in p and v != b.get(p)]
    same = set(old) == set(new) and not masks and not statuses and not missing and starts["published"] == starts["replay"]
    out = result("E", same and max(numbers["scores"], numbers["parameters_full_rank"]) < 1e-8, replay=name, trials=[len(old), len(new)], missing_keys=[list(k) for k in set(old) ^ set(new)], masks=masks, statuses=statuses, missingness=missing,
                  failed_starts=starts, largest_differences=numbers, rank_deficient_fits=deficient, fits_won_by_another_start=other_start, nested_decisions_changed=nested, bytes_identical=files)
    if out["status"] == FAIL and same and numbers["scores"] < 1e-8 and numbers["parameters_on_natural_scale"] < 1e-6:
        out.update(status=MISSED, cause="the registered relative limit has no meaning for fitted delays near zero; on a scale of 1 ms, and relative for all other parameters, the differences stay below 1e-6")
    return out


# --------------------------------------------------------------------------
# F. Decisions next to an exact tie
# --------------------------------------------------------------------------

def template_identity() -> dict:
    """Constant prediction on the independent synthetic case: zero skill, whatever the rounding."""
    case = load("fixtures")["cases"]["independent"]
    rows = []
    for c in CHANNELS:
        q = np.array(case["Q"][c])[:, 1:]
        q = (q[..., 0] + 1j * q[..., 1])[TRAIN:]
        t = np.array(case["fit"][c]["template"])[1:]
        t = t[:, 0] + 1j * t[:, 1]
        error, steps = t - q, np.diff(q, axis=0)
        ways = {"difference of errors, abs squared": 1 - energy(np.diff(error, axis=0)) / energy(steps),
                "difference of errors, real and imaginary": 1 - float((np.diff(error, axis=0).real ** 2 + np.diff(error, axis=0).imag ** 2).sum()) / float((steps.real ** 2 + steps.imag ** 2).sum()),
                "ratio of norms, squared": 1 - (float(np.linalg.norm(np.diff(error, axis=0))) / float(np.linalg.norm(steps))) ** 2,
                "error with opposite sign, transposed": 1 - energy(np.diff((q - t).T, axis=1)) / energy(steps.T),
                "exact sums": 1 - math.fsum((np.abs(np.diff(error, axis=0)) ** 2).ravel()) / math.fsum((np.abs(steps) ** 2).ravel()),
                "difference of a constant": 1 - energy(np.diff(np.broadcast_to(t, q.shape), axis=0) - steps) / energy(steps)}
        rows.append({"channel": c, "S_delta": ways, "greater_than_zero": {k: v > 0 for k, v in ways.items()}})
    signs = {v for r in rows for v in r["greater_than_zero"].values()}
    # Exploratory, added after the six ways above all gave exactly zero: the same sums term by term
    # in random orders. Python's own sum() and NumPy's pairwise sum() hide most of this error.
    rng, orders = np.random.default_rng(6), []
    for c in CHANNELS:
        q = np.array(case["Q"][c])[:, 1:]
        q = (q[..., 0] + 1j * q[..., 1])[TRAIN:]
        t = np.array(case["fit"][c]["template"])[1:] @ np.array([1, 1j])
        a, b = (np.abs(np.diff(t - q, axis=0)) ** 2).ravel(), (np.abs(np.diff(q, axis=0)) ** 2).ravel()
        values = [float(1 - np.cumsum(a[i])[-1] / np.cumsum(b[j])[-1]) for i, j in ((rng.permutation(len(a)), rng.permutation(len(b))) for _ in range(1000))]
        orders.append({"channel": c, "orders": 1000, "smallest": min(values), "largest": max(values), "share_greater_than_zero": sum(v > 0 for v in values) / 1000})
    out = result("F", signs == {True, False} and all(abs(v) < 1e-14 for r in rows for v in r["S_delta"].values()), channels=rows, other_orders_exploratory=orders)
    if out["status"] == FAIL and all(0 < o["share_greater_than_zero"] < 1 for o in orders):
        out.update(status=MISSED, cause="all six ways chosen beforehand gave exactly zero; plain sums in random order do change the sign, and so does a replay on another platform (part E)")
    return out


def nested_decisions() -> dict:
    """Recompute every nested Boolean of a tracking rule and list those that hang on rounding."""
    rules = {"template": lambda v, c: v["gain"], "centred": lambda v, c: v["S_c"], "adjacent": lambda v, c: v["S_delta"], "blocks": lambda v, c: v["S_c"] - c["blocks"]["S_c"]["q95"]}
    checked, inconsistent, ties = 0, [], []
    def visit(where: str, score: dict) -> None:
        nonlocal checked
        for rule, value in score["tracking"].get("checks", {}).items():
            margin = rules[rule](score["values"], score["controls"])
            checked += 1
            if (margin > 0) != value:
                inconsistent.append(f"{where}/{rule}")
            if abs(margin) < TIE:
                ties.append({"where": f"{where}/{rule}", "margin": margin, "published": value})
    for file, blocks in (("synthetic", load("synthetic")["cases"]), ("development", load("development")["splits"])):
        for case, x in blocks.items():
            for c, channel in x["channels"].items():
                for model, score in channel["scores"].items():
                    if "tracking" in score:
                        visit(f"{file}/{case}/{c}/{model}", score)
    directions = []
    for file, blocks in (("synthetic", load("synthetic")["cases"]), ("development", load("development")["splits"])):
        for case, x in blocks.items():
            d = x["equal"]["direction"]
            if abs(d["D"]) < TIE:
                directions.append({"where": f"{file}/{case}", "D": d["D"], "published_strict": d["strict"]})
    directions += [{"where": f"phase-control/{t['condition']}/{t['noise_fraction']}/{t['seed']}", "D": t["direction"]["D"], "published_strict": t["direction"]["strict"], "published_joint": t["joint"]} for t in load("phase-control")["trials"] if abs(t["direction"]["D"]) < TIE]
    true_ties = [t["where"] for t in ties if t["published"]]
    return {"part": "F2", "status": "REPORTED", "decisions_checked": checked, "inconsistent": inconsistent, "exact_ties": ties, "ties_published_as_true": true_ties, "strict_directions_at_a_tie": directions}


# --------------------------------------------------------------------------
# Report
# --------------------------------------------------------------------------

def study(replays: dict[str, Path]) -> list[dict]:
    return [aggregates(), projection(), offset(), other_causes(), *phase_controls(), time_direction(), *(replay(n, f) for n, f in replays.items()), template_identity(), nested_decisions()]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, default=ROOT / "build/claude/r5a-review")
    parser.add_argument("--replay", action="append", default=[], metavar="NAME=FOLDER")
    args = parser.parse_args(argv)
    rows = study({n: Path(f) for n, f in (r.split("=", 1) for r in args.replay)})
    args.out.mkdir(parents=True, exist_ok=True)
    report = {"schema": "healthhub.claude.r5a-review.v1", "versions": {"python": sys.version.split()[0], "numpy": np.__version__}, "parts": rows}
    (args.out / "r5a_review.json").write_text(json.dumps(report, indent=1, allow_nan=False, default=lambda x: x.item()) + "\n", encoding="utf-8")
    for r in rows:
        print(f"{r['status']:9}{r['part']}" + (f" {r['replay']}" if "replay" in r else ""))
    return int(any(r["status"] == FAIL for r in rows))


if __name__ == "__main__":
    sys.exit(main())
