"""R5B: runs a forecaster in its own process and checks when it speaks.

The harness sends one JSON object per line and waits for one answer per line:

    {"type": "open", "unit": ..., "rate": 1000, "nominal": 120000, "cutoff": 60000,
     "channels": ["a", "b"], "horizons": ["next_event", "fixed_300"],
     "training_flow": {"a": [...], "b": [...]}}            -> {"type": "ready", "models": [...]}
    {"type": "pressure", "first": n, "values": [...]}      -> {"type": "records", "records": [...]}
    {"type": "close"}                                       -> {"type": "closed"}

Flow is in mL/s and covers only samples before the cutoff. Pressure is in mmHg; null
is a missing sample. Every announcement at or after the cutoff must be answered in the
reply to the very message that contains its sample. A record has the fields described
in forecast_score.audit_ledger: origin, announced, last_input, valid, reason, values,
model, input, previous, seal. The candidate never receives the later flow, the true
onsets, the mechanism or the seed.

    python validation/forecast_adapter.py --serve-reference

runs the reference of this folder as such a process. Needs NumPy; the reference also
needs SciPy.
"""

from __future__ import annotations

import json
import math
import subprocess
import sys

import numpy as np

from forecast_cases import CHANNELS, CUTOFF, NOMINAL, RATE, Unit

HORIZONS = ("next_event", "fixed_300")


class CandidateError(RuntimeError):
    """The candidate broke the protocol; its forecasts cannot be scored."""


class Candidate:
    """A forecaster behind a pipe."""

    def __init__(self, command: list[str]) -> None:
        self.process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8")

    def ask(self, message: dict, expected: str) -> dict:
        try:
            self.process.stdin.write(json.dumps(message, allow_nan=False) + "\n")
            self.process.stdin.flush()
            line = self.process.stdout.readline()
            answer = json.loads(line) if line else {}
        except (BrokenPipeError, ValueError) as error:
            raise CandidateError(f"no valid answer to {message['type']}: {error}") from error
        if answer.get("type") != expected:
            raise CandidateError(f"expected {expected}, got {str(answer)[:200]}")
        return answer

    def close(self) -> None:
        try:
            if self.process.poll() is None:
                self.ask({"type": "close"}, "closed")
        except CandidateError:
            pass
        finally:
            self.process.kill()
            self.process.wait()
            self.process.stdin.close()
            self.process.stdout.close()


def drive(command: list[str], unit: Unit, chunk: int = 1, cutoff: int = CUTOFF) -> list[dict]:
    """Stream a unit to a fresh process; returns the ledger in the order in which it was issued.

    Up to the cutoff 1000 samples go in one message, afterwards chunk samples. With the default of one
    sample a record must come back before the next sample is sent, so looking ahead is impossible.
    Larger chunks are faster but leave that question to the identical-prefix tests.
    """
    candidate, ledger = Candidate(command), []
    try:
        candidate.ask({"type": "open", "unit": unit.name, "rate": RATE, "nominal": NOMINAL, "cutoff": cutoff, "channels": list(CHANNELS), "horizons": list(HORIZONS),
                       "training_flow": {c: unit.flow[i, :cutoff].tolist() for i, c in enumerate(CHANNELS)}}, "ready")
        for first in [*range(0, min(cutoff, len(unit.pressure)), 1000), *range(cutoff, len(unit.pressure), chunk)]:
            values = unit.pressure[first:min(first + 1000, cutoff) if first < cutoff else first + chunk].tolist()
            answer = candidate.ask({"type": "pressure", "first": first, "values": [v if math.isfinite(v) else None for v in values]}, "records")
            for record in answer["records"]:
                if not first <= record["announced"] < first + len(values):
                    raise CandidateError(f"{record.get('origin')}: issued at sample {first + len(values) - 1} for an announcement at {record['announced']}")
                ledger.append(record)
    finally:
        candidate.close()
    return ledger


def serve(make_engine) -> None:
    """Child side: wraps an engine with push() and ledger."""
    engine, sent = None, 0
    for line in sys.stdin:
        message = json.loads(line)
        if message["type"] == "open":
            engine, sent = make_engine(message["unit"], np.array([message["training_flow"][c] for c in CHANNELS])), 0
            answer = {"type": "ready", "models": ["reference"]}
        elif message["type"] == "pressure":
            engine.push(np.array([math.nan if v is None else v for v in message["values"]], dtype=float))
            answer, sent = {"type": "records", "records": engine.ledger[sent:]}, len(engine.ledger)
        else:
            answer = {"type": "closed"}
        print(json.dumps(answer, allow_nan=False), flush=True)


if __name__ == "__main__":
    if sys.argv[1:] != ["--serve-reference"]:
        sys.exit("usage: forecast_adapter.py --serve-reference")
    from forecast_reference import Engine

    serve(Engine)
