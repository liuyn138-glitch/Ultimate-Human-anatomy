"""R5B amendment 1: evaluation of a candidate with six separate outcomes.

    transport       did the process keep the interface?               PASS, FAIL
    integrity       sealed in order, causal, independent of its name?  PASS, FAIL, NOT_TESTED
    eligibility     enough scored forecasts for a decision?            ELIGIBLE, INVALID
    predictive gain better than the strong baseline?                   DEMONSTRATED, NOT_DEMONSTRATED, NOT_DECIDED
    state           better than the same model without a store?        SUPPORTED, NOT_SUPPORTED, NOT_DECIDED
    physiology      never decided                                      NOT_IDENTIFIABLE

The experiment as a whole is VALID or INVALID. VALID is no praise: a candidate without any gain
can give a valid negative result. INVALID means that nothing was learned about the candidate.

Decisions come from the frozen decide() in forecast_score.py with the frozen thresholds. This
file can only withhold a statement, never add one. It replaces the candidate part (F5b) of
forecast_study.py, see reports/claude/R5B_AMENDMENT_1.md. Needs NumPy and SciPy.
"""

from __future__ import annotations

import hashlib
import hmac
import os
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from pathlib import Path

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

import numpy as np

from candidate_process import PATIENCE, TransportError, box_available, collect
from forecast_cases import CHANNELS, CUTOFF, MECHANISMS, NOMINAL, Unit, make
from forecast_reference import Engine, Scripted, run
from forecast_score import COMPARISONS, MARGIN, UNITS, audit_ledger, canonical, decide, lower_bound, score
from forecast_study import futures

PASS, FAIL, NOT_TESTED = "PASS", "FAIL", "NOT_TESTED"
VALID, INVALID, NOT_DECIDED = "VALID", "INVALID", "NOT_DECIDED"
WITHOUT_STORE = ("reset", "memoryless")


@dataclass(frozen=True)
class Plan:
    """What is evaluated. Only the default is the frozen design; smaller plans serve the tests."""

    mechanisms: tuple[str, ...] = MECHANISMS
    units: int = UNITS
    samples: int = NOMINAL
    prefix_runs: int = 6


@dataclass(frozen=True)
class Case:
    name: str                  # what the candidate is told in the scored run
    mechanism: str
    index: int
    seed: int


def token(key: bytes, *parts: object) -> bytes:
    """Keyed digest of some labels; without the key it is unpredictable."""
    return hmac.new(key, canonical([str(p) for p in parts]), hashlib.sha256).digest()


def alias(key: bytes, mechanism: str, index: int, run_number: int) -> str:
    """Name of a case in one run. Every run of the same case has another name."""
    return token(key, "name", mechanism, index, run_number).hex()[:24]


def cases(key: bytes, plan: Plan = Plan()) -> list[Case]:
    """All cases in the order of evaluation. Names, seeds and order follow from the secret key only."""
    found = [Case(alias(key, m, i, 0), m, i, int.from_bytes(token(key, "seed", m, i)[:16], "big")) for m in plan.mechanisms for i in range(plan.units)]
    return sorted(found, key=lambda c: token(key, "order", c.mechanism, c.index))


# --------------------------------------------------------------------------
# One case
# --------------------------------------------------------------------------

def content(ledger: list[dict], before: int | None = None) -> list[tuple]:
    """What must not depend on the name of a case, the size of the messages or later samples."""
    return [(r["origin"].rsplit(":", 1)[-1], r["announced"], r["last_input"], r["valid"], r["input"], canonical(r["values"])) for r in ledger if before is None or r["announced"] < before]


def examine(job: tuple) -> dict:
    """Run one case. The scored run comes first, before the candidate has met the case in any form."""
    key, case, command, plan, model, options = job
    unit = make(case.name, case.mechanism, case.seed, samples=plan.samples)
    row = {"unit": case.name, "mechanism": case.mechanism, "index": case.index, "transport": None, "violations": [], "comparisons": 0, "ledger_sha256": None, "score": None, "diagnostics": None}
    fresh = lambda n: {"name": alias(key, case.mechanism, case.index, n), **options}
    try:
        ledger = collect(command, unit, 1, **options)
        row["ledger_sha256"] = hashlib.sha256(canonical(ledger)).hexdigest()
        again = collect(command, unit, 1000, **fresh(1))
        if content(again) != content(ledger):
            same_name = collect(command, unit, 1000, **options)
            row["violations"].append("forecasts depend on the name of the case" if content(same_name) == content(ledger) else "forecasts depend on the size of the messages, so samples after the announcement were used")
        row["comparisons"] += bool(ledger)
        marks, rng = [r["announced"] for r in ledger], np.random.default_rng(case.seed)
        for n in range(plan.prefix_runs if marks else 0):
            m = marks[int(rng.integers(max(1, len(marks) - 3)))] + 1
            kind, rest = list(futures(unit.pressure, m, rng).items())[n % 7]
            other = collect(command, Unit(unit.name, np.concatenate([unit.pressure[:m], rest]), unit.flow, unit.onsets, unit.mechanism, {}), 1000, **fresh(2 + n))
            if content(other, m) != content(again, m):
                row["violations"].append(f"earlier forecasts change with later pressure ({kind})")
            row["comparisons"] += 1
    except TransportError as error:
        row["transport"] = str(error)
        return row
    row.update(evaluate_ledger(unit, ledger, model))
    return row


def evaluate_ledger(unit: Unit, ledger: list[dict], model: str) -> dict:
    """Score one ledger against the frozen baselines at the candidate's own origins."""
    faults, marks, names = audit_ledger(ledger, unit.name, unit.pressure), [r["announced"] for r in ledger], [model, *(f"{model}_{v}" for v in WITHOUT_STORE)]
    valid, increasing = [r for r in ledger if r["valid"]], all(a < b for a, b in zip(marks, marks[1:]))
    beside = {}
    if valid and increasing:
        training = unit.flow[:, :CUTOFF]
        engine = Engine(unit.name, training, detector=Scripted(run(unit.name, unit.pressure[:CUTOFF], training).marks + marks))
        engine.push(unit.pressure)
        beside = {r["announced"]: r for r in engine.ledger}
        faults += ["no baseline at some origins"] if any(not beside[r["announced"]]["valid"] for r in valid) else []
    complete = [n for n in names if valid and all(n in r["values"].get(c, {}).get(h, {}) for r in valid for c in CHANNELS for h in ("next_event", "fixed_300"))]
    view = []
    for r in ledger if increasing else []:
        known = r["valid"] and beside[r["announced"]]["valid"]
        values = {c: {h: {**{n: r["values"][c][h][n] for n in complete}, **{f"reference {k}": v for k, v in row.items()}} for h, row in by.items()} for c, by in beside[r["announced"]]["values"].items()} if known else {}
        view.append({**r, "valid": known, "values": values})
    wanted = {"predictive_gain": (model, "reference strong"), **{f"state_vs_{v}": (model, f"{model}_{v}") for v in WITHOUT_STORE}}
    extra = {"against_reference": (model, "reference continuous"), **{f"own_{v}_vs_reference": (f"{model}_{v}", f"reference {v}") for v in WITHOUT_STORE}}
    result = score(unit, view, [r["announced"] for r in view], comparisons=wanted | extra)
    diagnostics = {h: {n: part["skills"].pop(n) for n in extra} for h, part in result["horizons"].items()}
    return {"score": {**result, "faults": faults}, "diagnostics": diagnostics}


# --------------------------------------------------------------------------
# Six outcomes
# --------------------------------------------------------------------------

def judge(rows: list[dict], plan: Plan = Plan()) -> dict:
    """Turn the rows of all cases into separate outcomes. Uses nothing but the rows."""
    broken = [f"{r['unit']}: {r['transport']}" for r in rows if r["transport"]]
    if len(rows) != len(plan.mechanisms) * plan.units:
        broken.append(f"{len(rows)} cases instead of {len(plan.mechanisms) * plan.units}")
    answered = [r for r in rows if not r["transport"]]
    defects = [f"{r['unit']}: {v}" for r in answered for v in [*r["violations"], *r["score"]["faults"][:3]]]
    tested = bool(answered) and not broken and all(r["comparisons"] for r in answered)
    integrity = {"status": FAIL if defects else PASS if tested else NOT_TESTED, "comparisons": sum(r["comparisons"] for r in rows), "reasons": defects or ([] if tested else ["a case without any sealed record cannot be tested"])}
    trusted = not broken and integrity["status"] == PASS
    eligibility, gain, state = {}, {}, {}
    for m in plan.mechanisms:
        units = [r["score"] for r in answered if r["mechanism"] == m]
        frozen = decide(units)
        ok = frozen["status"] == "SCORED"
        eligibility[m] = {"status": "ELIGIBLE" if ok else INVALID, "eligible": sum(u["eligible"] for u in units), "scored": sum(u["horizons"]["next_event"]["scored"] for u in units),
                          "false": sum(u["false"] for u in units), "late": sum(u["late"] for u in units), "reasons": frozen["faults"]}
        reasons = [] if trusted else ["transport or integrity failed, so no forecast of this candidate is used"]
        skills = {n: [u["horizons"]["next_event"]["skills"].get(n) for u in units] for n in COMPARISONS}
        measured = {n: {"mean_skill": float(np.mean(v)), "lower_bound": lower_bound(v)} for n, v in skills.items() if trusted and len(v) == plan.units > 1 and None not in v}
        gain[m] = {"status": ("DEMONSTRATED" if frozen["predictive_gain"] else "NOT_DEMONSTRATED") if ok and trusted else NOT_DECIDED, "reasons": reasons + frozen["faults"], "measured": measured.get("predictive_gain")}
        claim, weak = ok and trusted and frozen["state_attribution"], []
        if claim:
            for v in WITHOUT_STORE:
                against = [r["diagnostics"]["next_event"][f"own_{v}_vs_reference"] for r in answered if r["mechanism"] == m]
                if None in against or float(np.mean(against)) < -MARGIN:
                    weak.append(f"the candidate's own variant {v} is weaker than the frozen reference's, so beating it shows nothing")
        state[m] = {"status": NOT_DECIDED if weak or not (ok and trusted) else "SUPPORTED" if claim else "NOT_SUPPORTED", "reasons": reasons + frozen["faults"] + weak, "measured": {n: measured[n] for n in measured if n != "predictive_gain"} or None}
    eligible = all(e["status"] == "ELIGIBLE" for e in eligibility.values())
    valid = trusted and eligible
    finding = None
    if valid:
        finding = {"positive_control": gain["storage"]["status"] if "storage" in gain else None, "gain_in": [m for m in gain if gain[m]["status"] == "DEMONSTRATED"], "state_in": [m for m in state if state[m]["status"] == "SUPPORTED"],
                   "state_claimed_without_a_slow_store": [m for m in state if state[m]["status"] == "SUPPORTED" and m not in ("storage", "instrument")]}
    return {"evaluation": VALID if valid else INVALID, "finding": finding, "outcomes": {
        "transport": {"status": FAIL if broken else PASS, "reasons": broken}, "integrity": integrity,
        "eligibility": {"status": "ELIGIBLE" if eligible else INVALID, "eligible": sum(e["eligible"] for e in eligibility.values()), "scored": sum(e["scored"] for e in eligibility.values()), "mechanisms": eligibility},
        "predictive_gain": gain, "state_attribution": state, "physiology": "NOT_IDENTIFIABLE"}}


def evaluate(command: list[str], key: bytes, plan: Plan = Plan(), model: str = "candidate", root: Path | None = None, expose: tuple[str, ...] = (), patience: float = PATIENCE, box: bool | None = None, workers: int = 4) -> dict:
    """Run all cases and judge them. The same key and the same candidate give the same result."""
    box = box_available() if box is None else box
    options = {"root": root, "expose": tuple(expose), "patience": patience, "box": box}
    with ProcessPoolExecutor(workers) as pool:
        rows = list(pool.map(examine, [(key, c, command, plan, model, options) for c in cases(key, plan)]))
    return {"schema": "healthhub.claude.r5b-candidate.v1", "amendment": "1.1.0", "design": "frozen" if plan == Plan() else "partial, for tests only", "isolation": "closed box" if box else "separate process only", "model": model, **judge(rows, plan), "units": rows}
