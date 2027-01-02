"""R5B experiments: identical prefixes, detectors, memory, mechanisms, readiness.

    python validation/forecast_study.py --out build/claude/r5b-dev                    # development seeds
    python validation/forecast_study.py --out build/claude/r5b-final --withheld FILE  # after the freeze
    python validation/forecast_study.py --out ... --candidate "CMD" --candidate-head SHA   # adds a candidate

The rules are fixed in data/r5b_freeze.json and explained in reports/claude/R5B_PROTOCOL.md.
Only synthetic signals are used. Needs NumPy and SciPy.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import shlex
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

import numpy as np
from scipy.signal import find_peaks, lfilter

from check import FAIL, PASS, prepare_output, write_json
from dataset import InputError
from forecast_adapter import CandidateError, drive
from forecast_cases import CHANNELS, CUTOFF, MECHANISMS, NOMINAL, STEP, Unit, lag_weights, make, stress_sequence
from forecast_reference import Detector, Engine, Frozen, Scripted, run
from forecast_score import COMPARISONS, HORIZONS, UNITS, decide, score

HERE = Path(__file__).resolve().parent
FREEZE = json.loads((HERE / "data/r5b_freeze.json").read_text(encoding="utf-8"))
CHUNKS = (1, 7, 160, 1000)


def result(name: str, question: str, rule: str, ok: bool, **data: object) -> dict:
    return {"id": name, "question": question, "rule": rule, "status": PASS if ok else FAIL, **data}


def records_before(engine, sample: int) -> bytes:
    return json.dumps([r for r in engine.ledger if r["announced"] < sample], sort_keys=True, allow_nan=False).encode()


# --------------------------------------------------------------------------
# 1. Identical prefixes
# --------------------------------------------------------------------------

def futures(p: np.ndarray, m: int, rng: np.random.Generator) -> dict[str, np.ndarray]:
    """Continuations that share samples 0..m-1 with p and differ from sample m on."""
    rest = p[m:]
    spike = rest.copy()
    spike[0] += 25.0
    gaps = rest.copy()
    gaps[rng.random(len(gaps)) < 0.02] = math.nan
    gaps[0] = math.nan
    return {"one later sample": spike, "other pressure": 80 + 15 * np.sin(np.arange(len(rest)) / 29) + rng.normal(size=len(rest)), "other timing": np.interp(np.arange(len(rest)) * 0.83, np.arange(len(rest)), rest),
            "truncated": rest[:400], "extended": np.concatenate([rest, rest[:5000]]), "missing samples": gaps, "flat": np.full(len(rest), 80.0)}


class Peeking(Engine):
    """Deliberate leak: takes the trigger pressure one sample after the announcement."""

    def __init__(self, unit: str, training_flow: np.ndarray, whole: np.ndarray) -> None:
        super().__init__(unit, training_flow)
        self.whole = whole

    def _outlook(self, x: np.ndarray, b: int) -> tuple[np.ndarray, np.ndarray]:
        later = self.whole[b + 1] if b + 1 < len(self.whole) else math.nan
        return super()._outlook(np.where(np.arange(len(x)) == 4, later, x) if math.isfinite(later) else x, b)


class Foretelling(Engine):
    """Deliberate leak: knows the length of the interval that has just begun, like a method that waits for the whole beat."""

    def __init__(self, unit: str, training_flow: np.ndarray, whole: np.ndarray) -> None:
        super().__init__(unit, training_flow)
        self.all_marks = online_marks(whole)

    def _outlook(self, x: np.ndarray, b: int) -> tuple[np.ndarray, np.ndarray]:
        path, length = super()._outlook(x, b)
        later = [m - b for m in self.all_marks if b < m <= b + path.shape[1]]
        return path, np.array(later[:1]) if later else length


def prefix_case(job: tuple[str, int]) -> dict:
    """All comparisons for one unit: full runs in chunks, snapshots, resumed runs and two leaks."""
    mechanism, seed = job
    unit, rng = make(f"prefix-{mechanism}-{seed}", mechanism, seed), np.random.default_rng(seed)
    p, training = unit.pressure, unit.flow[:, :CUTOFF]
    whole = run(unit.name, p, training)
    same, compared, leaks = 0, 0, {"one sample": 0, "whole beat": 0}
    for chunk in CHUNKS:
        compared += 1
        same += json.dumps(run(unit.name, p, training, chunk).ledger) == json.dumps(whole.ledger)
    # The flow after the cutoff is never handed over; the engine keeps none of the training flow either.
    marks = [r["announced"] for r in whole.ledger]
    cuts = sorted({marks[i] + 1 for i in rng.choice(len(marks) - 3, 3, replace=False)} | {int(rng.integers(CUTOFF + 1000, NOMINAL - 6000))})
    engine, at = Engine(unit.name, training), 0
    for m in cuts:
        engine.push(p[at:m])
        at, reference = m, records_before(whole, m)
        for name, rest in futures(p, m, rng).items():
            for chunk in (1, 1000):
                resumed = engine.snapshot()
                for k in range(0, len(rest), chunk):
                    resumed.push(rest[k:k + chunk])
                compared += 1
                same += records_before(resumed, m) == reference and [x for x in resumed.marks if x < m] == [x for x in whole.marks if x < m]
        fresh = run(unit.name, np.concatenate([p[:m], futures(p, m, np.random.default_rng(1))["other pressure"]]), training, 1000)
        compared += 1
        same += records_before(fresh, m) == reference
        for label, kind in (("one sample", Peeking), ("whole beat", Foretelling)):
            outputs = []
            for future in (p[m:], futures(p, m, np.random.default_rng(1))["one later sample" if label == "one sample" else "other timing"]):
                leaky = kind(unit.name, training, np.concatenate([p[:m], future]))
                leaky.push(np.concatenate([p[:m], future])[:m])
                outputs.append(records_before(leaky, m))
            leaks[label] += outputs[0] != outputs[1]
    return {"unit": unit.name, "compared": compared, "identical": same, "cuts": len(cuts), "cuts_after_an_announcement": len(cuts) - 1, "leaks_detected": leaks}


def identical_prefixes(pool: ProcessPoolExecutor, seeds: list[int]) -> dict:
    rows = list(pool.map(prefix_case, [(m, s) for s in seeds for m in ("storage", "clock", "drift")]))
    ok = all(r["identical"] == r["compared"] for r in rows) and all(r["leaks_detected"]["one sample"] >= r["cuts_after_an_announcement"] and r["leaks_detected"]["whole beat"] >= r["cuts_after_an_announcement"] for r in rows)
    return result("F1", "Do earlier forecasts stay byte-identical whatever comes later?", "every comparison is identical; both deliberate leaks (one later sample, length of the whole beat) are detected at every cut placed right after an announcement", ok,
                  comparisons=sum(r["compared"] for r in rows), identical=sum(r["identical"] for r in rows), rows=rows)


# --------------------------------------------------------------------------
# 2. Detectors
# --------------------------------------------------------------------------

def offline_marks(p: np.ndarray) -> np.ndarray:
    """A whole-record detector: peaks of p[n] - p[n-8] of at least 3 mmHg, 165 samples apart, placed at the centre."""
    return find_peaks(p[8:] - p[:-8], height=3, distance=165)[0] + 4


def online_marks(p: np.ndarray) -> list[int]:
    detector = Detector()
    return [n for n, x in enumerate(p.tolist()) if detector.push(n, x)]


def detectors() -> dict:
    """The prescribed sequence: a later, larger pulse moves an old mark of the offline detector, never of the online one."""
    plain, pulse, longer = stress_sequence(), stress_sequence(extra_pulse=True), stress_sequence(append=600)
    first = int(np.flatnonzero(plain != pulse)[0])
    a, b, c = offline_marks(plain), offline_marks(pulse), offline_marks(longer)
    half = lambda marks: int(marks[(len(marks) - 1) // 2])
    x, y, z = online_marks(plain), online_marks(pulse), online_marks(longer)
    online = {"first_altered_sample": first, "marks": len(x), "first_marks": x[:3], "unchanged_before_the_change": [m for m in x if m < first] == [m for m in y if m < first], "unchanged_when_extended": x == z[:len(x)],
              "announced_after_the_change": [m for m in y if first <= m < 6_500]}
    offline = {"removed": sorted(map(int, set(a) - set(b))), "added": sorted(map(int, set(b) - set(a))), "moved_mark_is_older_than_the_change": bool(min(set(a) - set(b)) < first), "half_count_edge": [half(a), half(c)]}
    expected = FREEZE["detector_stress"]
    ok = online["unchanged_before_the_change"] and online["unchanged_when_extended"] and offline["removed"] == expected["removed"] and offline["added"] == expected["added"] and offline["half_count_edge"] == expected["half_count_edge"] and first == expected["first_altered_sample"]
    return result("F2", "Can a later pulse change an announcement that was already made?", "the online marks before the change stay; the offline detector moves 6200 to 6300 and its half-count edge from 6200 to 6500, as prescribed", ok, online=online, offline=offline)


# --------------------------------------------------------------------------
# 3. Memory
# --------------------------------------------------------------------------

def memory_formula() -> dict:
    """Two beds with equal future pressure and different initial store: the difference of the inlet flow is exact.

    q = (p - x)/Rp, C x' = q - x/Rd. With u = C/(1/Rp + 1/Rd) the difference of two solutions is
    -dx/Rp exp(-t/u), and its mean over samples 1..N is -dx/Rp (1 - exp(-N h/u))/(N expm1(h/u)).
    """
    rng, rows = np.random.default_rng(11), []
    for rp, rd, c in ((2.0, 8.0, 0.12), (30.0, 45.0, 0.008), (20.0, 60.0, 0.09), (5.0, 50.0, 1e-4)):
        u, h = c / (1 / rp + 1 / rd), STEP
        for n in (1, 200, 300, 450):
            p, start = 80 + 15 * np.cumsum(rng.normal(size=n + 1)) / math.sqrt(n + 1), (30.0, 41.0)
            d, a, b = lag_weights(u)
            flows = []
            for x0 in start:  # u x' = (Rd/(Rp+Rd)) p - x
                x = [x0]
                for k in range(n):
                    x.append(d * x[-1] + rd / (rp + rd) * (a * p[k] + b * p[k + 1]))
                flows.append((p - np.array(x)) / rp)
            difference = flows[1] - flows[0]
            exact = -(start[1] - start[0]) / rp * np.exp(-np.arange(n + 1) * h / u)
            ratio = -math.expm1(-n * h / u) / (n * math.expm1(h / u)) if n * h / u < 700 else 1 / (n * math.expm1(h / u))
            rows.append({"time_constant_s": u, "samples": n, "pointwise_error": float(np.abs(difference - exact).max() / abs(exact[0])), "mean_over_initial": float(difference[1:].mean() / difference[0]), "formula": ratio})
    worst = max(max(r["pointwise_error"], abs(r["mean_over_initial"] - r["formula"])) for r in rows)
    return result("F3a", "How much of an initial store is left in the next beat's mean flow?", "simulation and formula agree within 1e-9", worst < 1e-9, worst=worst, rows=rows)


def unit_result(job: tuple) -> dict:
    """Run and score one unit; job = (name, mechanism, seed, options)."""
    name, mechanism, seed, options = job
    unit = make(name, mechanism, seed, **options)
    engine = run(name, unit.pressure, unit.flow[:, :CUTOFF])
    out = score(unit, engine.ledger, engine.marks, oracle=oracle_values(engine, unit))
    if isinstance(engine.model, Frozen):
        out["chosen"] = {c: {"strong": engine.model.parts[c, "next_event"].strong, "tau_s": engine.model.parts[c, "next_event"].responses["continuous"].tau} for c in CHANNELS}
    return out


def oracle_values(engine: Engine, unit: Unit) -> dict | None:
    """Diagnostic only: the continuous model with the true coming pressure and interval."""
    if not isinstance(engine.model, Frozen):
        return None
    p, out, following = unit.pressure, {}, dict(zip(engine.marks[:-1], engine.marks[1:]))
    for (channel, horizon), part in engine.model.parts.items():
        r, row = part.responses["continuous"], {}
        d, a, b = lag_weights(r.tau)
        z = lfilter([b, a], [1, -d], p, zi=[p[0] - b * p[0]])[0]
        for record in engine.ledger:
            at = record["announced"]
            stop = following.get(at, at) if horizon == "next_event" else min(at + 300, len(p) - 1)
            row[at] = r.offset + r.conductance * p[at + 1:stop + 1].mean() + r.extra * (p[at + 1:stop + 1].mean() - z[at + 1:stop + 1].mean()) if stop > at else math.nan
        out[channel, horizon] = row
    return out


def memory_sweep(pool: ProcessPoolExecutor, seeds: list[int]) -> dict:
    """The same store with other time constants and noise levels; the endpoint stays the same."""
    cells = [(lag, noise) for lag in (0.03, 0.1, 0.3, 1.0, 3.0) for noise in (0.02, 0.2)] + [(1.0, 0.6)]
    jobs = [(f"memory-{lag}-{noise}-{s}", "storage", s, {"lag": lag, "noise": noise}) for lag, noise in cells for s in seeds]
    done, rows = list(pool.map(unit_result, jobs)), []
    for i, (lag, noise) in enumerate(cells):
        part = done[i * len(seeds):(i + 1) * len(seeds)]
        values = [[u["horizons"]["next_event"]["skills"][k] for u in part] for k in ("state_vs_reset", "state_vs_memoryless")]
        rows.append({"time_constant_s": lag, "noise": noise, "units": len(part), "left_after_300_ms": math.exp(-0.3 / lag), "mean_share_left": -math.expm1(-0.3 / lag) / (300 * math.expm1(STEP / lag)),
                     "state_vs_reset": float(np.mean(values[0])), "state_vs_memoryless": float(np.mean(values[1]))})
    at = lambda lag, noise: next(min(r["state_vs_reset"], r["state_vs_memoryless"]) for r in rows if r["time_constant_s"] == lag and r["noise"] == noise)
    limits = FREEZE["memory_sweep"]
    ok = at(1.0, 0.02) > limits["visible_above"] and abs(at(0.03, 0.02)) < limits["invisible_below"]
    return result("F3b", "For which time constants and noise can carried state be seen at all?", "visible at 1 s and 2 % noise (positive control), invisible at 30 ms; the other cells are reported", ok, rows=rows)


# --------------------------------------------------------------------------
# 4. Mechanisms
# --------------------------------------------------------------------------

def mechanisms(pool: ProcessPoolExecutor, seeds: dict[str, list[int]], label: str) -> dict:
    """Studies of six units each; counts declarations against the frozen limits."""
    limits, rows, units, studies = FREEZE["operating_limits"], [], [], len(next(iter(seeds.values()))) // UNITS
    jobs = [(f"{label}-{m}-{i}", m, s, {}) for m in MECHANISMS for i, s in enumerate(seeds[m])]
    done = list(pool.map(unit_result, jobs, chunksize=4))
    for m in MECHANISMS:
        mine = [u for u in done if u["mechanism"] == m]
        decisions = [decide(mine[k * UNITS:(k + 1) * UNITS]) for k in range(studies)]
        count = lambda key: sum(d[key] is True for d in decisions)
        row = {"mechanism": m, "studies": studies, "invalid": sum(d["status"] == "INVALID" for d in decisions), "predictive_gain": count("predictive_gain"), "state_attribution": count("state_attribution"),
               "mean_skill": {k: float(np.mean([u["horizons"]["next_event"]["skills"][k] for u in mine if u["horizons"]["next_event"]["skills"][k] is not None])) for k in COMPARISONS},
               "sd_over_units": {k: float(np.std([u["horizons"]["next_event"]["skills"][k] for u in mine if u["horizons"]["next_event"]["skills"][k] is not None], ddof=1)) for k in COMPARISONS},
               "physiology": sorted({d["physiology"] for d in decisions})}
        rule = limits[m]
        checks = []
        for key, (kind, bound) in rule.items():
            allowed = math.floor(bound * studies + 1e-9) if kind == "at most" else math.ceil(bound * studies - 1e-9)
            checks.append({"statement": key, "rule": f"{kind} {allowed} of {studies}", "met": row[key] <= allowed if kind == "at most" else row[key] >= allowed})
        row["checks"] = checks
        rows.append(row)
        units += mine
    control = all(c["met"] for r in rows if r["mechanism"] == "storage" for c in r["checks"])
    ok = all(c["met"] for r in rows for c in r["checks"]) and all(r["invalid"] == 0 and r["physiology"] == ["NOT_IDENTIFIABLE"] for r in rows)
    return result("F4", "How often is a gain or a carried state declared, and when wrongly?", "the frozen operating limits of data/r5b_freeze.json hold for every mechanism", ok, seeds=label, positive_control_passed=control,
                  conclusion="carried state can be ruled out only where the positive control passes" if control else "the positive control failed: a null result says nothing about memory", rows=rows, units=units)


def indistinguishable() -> dict:
    """A store driven by m and two slow sensors on a bed without a store give the same readings."""
    from forecast_cases import lead_lag, sensor_readings

    rng, rows = np.random.default_rng(5), []
    for lead, lag in ((0.10, 0.03), (0.6, 0.2), (3.0, 1.0)):
        p = 80 + np.cumsum(rng.normal(size=60_000)) * 0.05
        m, q = sensor_readings(p, 0.012, lead, lag)
        bed = 0.012 * lead_lag(m, lead, lag)
        s = 2j * np.pi * np.geomspace(1e-3, 1e3, 200)
        reading = (1 / (1 + s * lag)) / (1 / (1 + s * lead))           # q/m for the two sensors
        store = lead / lag + (1 - lead / lag) / (1 + s * lag)          # q/m for the bed with a store
        rows.append({"lead_s": lead, "lag_s": lag, "transfer_function_difference": float(np.abs(store / reading - 1).max()), "largest_difference_over_flow_range": float(np.abs(bed - q).max() / np.ptp(q))})
    ok = all(r["transfer_function_difference"] < 1e-12 and r["largest_difference_over_flow_range"] < 1e-5 for r in rows)
    return result("F4b", "Can slow sensors be told from a vascular store?", "no: the transfer functions agree within 1e-12 and the sampled readings within 1e-5 of the flow range, so physiology is never decided", ok, rows=rows)


# --------------------------------------------------------------------------
# 5. Candidate
# --------------------------------------------------------------------------

def harness(seed: int, label: str) -> dict:
    """The reference in its own process must give the ledger that it gives here, in chunks and sample by sample."""
    child = [sys.executable, str(HERE / "forecast_adapter.py"), "--serve-reference"]
    unit, end = make(f"{label}-adapter", "storage", seed), CUTOFF + 3000
    short = Unit(unit.name, unit.pressure[:end], unit.flow[:, :end], unit.onsets[unit.onsets < end], unit.mechanism, unit.truth)
    ledger, single = drive(child, unit, 1000), drive(child, short, 1)
    same = json.dumps(run(unit.name, unit.pressure, unit.flow[:, :CUTOFF]).ledger) == json.dumps(ledger)
    agree = json.dumps([r for r in ledger if r["announced"] < end]) == json.dumps(single)
    return result("F5a", "Is the harness ready for a candidate?", "the reference gives the same ledger in its own process, in chunks and sample by sample", same and agree, forecasts=len(ledger))


def candidate_seeds(head: str) -> dict[str, list[int]]:
    """Seeds that nobody can know before the candidate's commit exists; anyone can rebuild them afterwards."""
    if len(head) != 40 or set(head) - set("0123456789abcdef"):
        raise ValueError("the full commit SHA of the candidate is needed")
    return {m: [int.from_bytes(hashlib.sha256(f"healthhub-r5b|{FREEZE['withheld']['sha256']}|{head}|{m}|{i}".encode()).digest()[:7], "big") for i in range(UNITS)] for m in MECHANISMS}


def candidate_unit(job: tuple) -> dict:
    """Stream one unit, score it against the reference baselines at the candidate's own origins, and try other futures."""
    command, name, mechanism, seed, model = job
    unit = make(name, mechanism, seed)
    p, training = unit.pressure, unit.flow[:, :CUTOFF]
    try:
        ledger, chunks = drive(command, unit), drive(command, unit, 1000)   # scored run: sample by sample
        marks = [r["announced"] for r in ledger]
        early = run(name, p[:CUTOFF], training).marks      # calibration origins of the reference
        engine = Engine(name, training, detector=Scripted(early + marks))
        engine.push(p)
        beside = {r["announced"]: r for r in engine.ledger}
        view = [{**r, "values": {c: {h: {**r["values"][c][h], **({f"reference {k}": v for k, v in beside[r["announced"]]["values"][c][h].items()} if beside[r["announced"]]["valid"] else {})} for h in HORIZONS} for c in CHANNELS} if r["valid"] else {}} for r in ledger]
        out = score(unit, view, marks, comparisons={"predictive_gain": (model, "reference strong"), "against_reference": (model, "reference continuous"), "state_vs_reset": (model, f"{model}_reset"), "state_vs_memoryless": (model, f"{model}_memoryless")})
        out["faults"] = score(unit, ledger, marks, comparisons={})["faults"]   # the seal covers the original record
        changed, rng = int(chunks != ledger), np.random.default_rng(seed)
        cuts = [marks[i] + 1 for i in rng.choice(max(1, len(marks) - 3), min(2, max(1, len(marks) - 3)), replace=False)] if marks else []
        for m in cuts:
            for rest in list(futures(p, m, rng).values())[:3]:
                other = drive(command, Unit(name, np.concatenate([p[:m], rest]), unit.flow, unit.onsets, mechanism, {}), 1000)
                changed += [r for r in other if r["announced"] < m] != [r for r in chunks if r["announced"] < m]
        out["prefix_violations"] = changed
        return out
    except CandidateError as error:
        return {"unit": name, "mechanism": mechanism, "protocol_error": str(error)}


def candidate(pool: ProcessPoolExecutor, command: list[str] | None, head: str | None, model: str) -> dict:
    question, rule = "Does the candidate keep the contract, and does it beat the strong baseline?", "no protocol error, no prefix violation, no fault in a ledger; gain and state are reported per mechanism"
    if command is None:
        return {"id": "F5b", "question": question, "rule": rule, "status": "PENDING", "reason": "no R5B candidate was available"}
    shared = [(command, f"shared-{m}", m, 1000, model) for m in MECHANISMS]
    hidden = [(command, f"candidate-{m}-{i}", m, s, model) for m, seeds in candidate_seeds(head).items() for i, s in enumerate(seeds)]
    rows = list(pool.map(candidate_unit, shared + hidden))
    ok = all("protocol_error" not in r and not r["faults"] and r["prefix_violations"] == 0 for r in rows)
    return result("F5b", question, rule, ok, head=head, model=model, units=rows)


def frozen_files() -> dict:
    """Digest of every file that the freeze covers."""
    return {name: hashlib.sha256((HERE / name).read_bytes().replace(b"\r\n", b"\n")).hexdigest() for name in FREEZE["files"]}


def render(data: dict) -> str:
    lines = ["# R5B challenge: results", "", f"Seeds: **{data['seeds']}**. Verdict: **{data['verdict']}**. Candidate: **{data['candidate']}**.", "", "| Test | Question | Rule | Status |", "|---|---|---|---|"]
    lines += [f"| {r['id']} | {r['question']} | {r['rule']} | {r['status']} |" for r in data["experiments"]]
    lines += ["", "| Mechanism | Gain declared | State declared | Mean gain over the strong baseline | Mean skill against reset | against memoryless | Limits met |", "|---|---:|---:|---:|---:|---:|---|"]
    for r in next(x for x in data["experiments"] if x["id"] == "F4")["rows"]:
        s = r["mean_skill"]
        lines.append(f"| {r['mechanism']} | {r['predictive_gain']}/{r['studies']} | {r['state_attribution']}/{r['studies']} | {s['predictive_gain']:+.3f} | {s['state_vs_reset']:+.3f} | {s['state_vs_memoryless']:+.3f} | {'yes' if all(c['met'] for c in r['checks']) else '**no**'} |")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--withheld", type=Path, help="seed manifest whose digest was published at the freeze")
    parser.add_argument("--candidate", help="command line of a candidate process, see forecast_adapter.py")
    parser.add_argument("--candidate-head", help="full commit SHA of the candidate; decides its withheld seeds")
    parser.add_argument("--candidate-model", default="candidate", help="name of the candidate's primary forecast in its records")
    parser.add_argument("--studies", type=int, default=4, help="development studies per mechanism")
    parser.add_argument("--workers", type=int, default=min(4, os.cpu_count() or 1))
    args = parser.parse_args(argv)
    if args.withheld:
        raw = args.withheld.read_bytes()
        if hashlib.sha256(raw).hexdigest() != FREEZE["withheld"]["sha256"]:
            print("ERROR: this is not the seed manifest of the freeze", file=sys.stderr)
            return 2
        seeds, label = json.loads(raw)["seeds"], "withheld"
        changed = [name for name, digest in frozen_files().items() if digest != FREEZE["files"][name]]
        if changed:
            print("ERROR: changed since the freeze: " + ", ".join(changed), file=sys.stderr)
            return 2
    else:
        seeds, label = {m: list(range(1000, 1000 + args.studies * UNITS)) for m in MECHANISMS}, "development"
    try:
        prepare_output(args.out)
    except InputError as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2
    with ProcessPoolExecutor(args.workers) as pool:
        rows = [detectors(), memory_formula(), indistinguishable(), harness(seeds["storage"][0], label)]
        rows += [identical_prefixes(pool, seeds["clock"][:2]), memory_sweep(pool, seeds["storage"][:UNITS]), mechanisms(pool, seeds, label)]
        rows.append(candidate(pool, shlex.split(args.candidate) if args.candidate else None, args.candidate_head, args.candidate_model))
    rows.sort(key=lambda r: r["id"])
    data = {"schema": "healthhub.claude.r5b.v1", "synthetic": True, "seeds": label, "verdict": FAIL if any(r["status"] == FAIL for r in rows) else PASS, "candidate": "tested" if args.candidate else "PENDING", "experiments": rows}
    write_json(args.out / "r5b.json", data)
    (args.out / "r5b.md").write_text(render(data), encoding="utf-8")
    for r in rows:
        print(f"{r['status']} {r['id']} {r['question']}")
    print(f"{data['verdict']}, candidate {data['candidate']}")
    return 0 if data["verdict"] == PASS else 1


if __name__ == "__main__":
    sys.exit(main())
