"""R5B: evaluation of a candidate. State of commit f480ae5, wrapped for the regression tests.

This file only gives the behaviour of forecast_study.py the interface that the tests in
test_candidate_evaluation.py expect. It corrects nothing yet.
"""

from __future__ import annotations

import functools
import json
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from unittest import mock

import forecast_study as study
from forecast_cases import MECHANISMS, NOMINAL, Unit, make
from forecast_score import UNITS

HEAD = "f480ae5b9d0f051c708af0e9d97cebcd501326cd"


@dataclass(frozen=True)
class Plan:
    mechanisms: tuple[str, ...] = MECHANISMS
    units: int = UNITS
    samples: int = NOMINAL
    prefix_runs: int = 6


@dataclass(frozen=True)
class Case:
    name: str
    mechanism: str
    seed: int


def cases(key: bytes, plan: Plan = Plan()) -> list[Case]:
    return [Case(f"candidate-{m}-{i}", m, study.candidate_seeds(HEAD)[m][i]) for m in plan.mechanisms for i in range(plan.units)]


def collect(command: list[str], unit: Unit, chunk: int = 1, **_: object) -> list[dict]:
    return study.drive(command, unit, chunk)


def evaluate(command: list[str], key: bytes, plan: Plan = Plan(), **_: object) -> dict:
    jobs = [(command, c.name, c.mechanism, c.seed, "candidate") for c in cases(key, plan)]
    with mock.patch.object(study, "make", functools.partial(make, samples=plan.samples)), ProcessPoolExecutor(4) as pool:
        try:
            rows = list(pool.map(study.candidate_unit, jobs))
        except BaseException:          # a silent candidate blocks the workers for ever
            for worker in list(pool._processes.values()):
                worker.kill()
            raise
    ok = all("protocol_error" not in r and not r["faults"] and r["prefix_violations"] == 0 for r in rows)
    return {"evaluation": "PASS" if ok else "FAIL", "units": json.loads(json.dumps(rows))}
