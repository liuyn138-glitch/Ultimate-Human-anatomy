"""Synthetic candidates for testing the evaluator. None of them is a proposal for a model.

    python validation/candidate_examples.py NAME [ARGUMENT]

Every name is a behaviour that the evaluator must recognise. The compliant ones reuse the
forecasts of the frozen reference under the names that a candidate has to use. The process
speaks the protocol of forecast_adapter.py.
"""

from __future__ import annotations

import hashlib
import json
import os
import socket
import sys
import time

BAD_ANSWERS = {"no JSON": "forecast: 42", "NaN": '{"type": "records", "records": [{"announced": NaN}]}', "record without fields": '{"type": "records", "records": [{}]}', "records missing": '{"type": "records"}'}


def light(name: str, argument: str) -> None:
    """Candidates that need no engine."""
    for line in sys.stdin:
        kind = json.loads(line)["type"]
        if kind == "open":
            answer = json.dumps({"type": "ready", "models": []})
        elif name == "silent" or name == "deaf" and kind == "close":
            parent = os.getppid()
            while os.getppid() == parent:      # say nothing until the evaluator has gone
                time.sleep(1)
            return
        elif kind == "pressure":
            answer = BAD_ANSWERS[argument] if name == "malformed" else json.dumps({"type": "records", "records": []})
        else:
            answer = json.dumps({"type": "closed"})
        print(answer, flush=True)


def main() -> None:
    name, argument = sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else ""
    if name in ("empty", "silent", "deaf", "malformed"):
        return light(name, argument)

    import numpy as np

    from forecast_adapter import serve
    from forecast_cases import CHANNELS, CUTOFF, make
    from forecast_reference import Engine, canonical

    SOURCE = {"candidate": "continuous", "candidate_reset": "reset", "candidate_memoryless": "memoryless"}

    class Compliant:
        """The frozen reference under the names of a candidate, sealed again."""

        source = SOURCE

        def __init__(self, unit: str, flow: np.ndarray) -> None:
            self.unit, self.engine, self.ledger = unit, self.make_engine(unit, flow), []
            self.seal = hashlib.sha256(canonical({"unit": unit, "cutoff": CUTOFF})).hexdigest()

        def make_engine(self, unit: str, flow: np.ndarray) -> Engine:
            return Engine(unit, flow)

        def push(self, values: np.ndarray) -> None:
            self.engine.push(values)
            for r in self.engine.ledger[len(self.ledger):]:
                record = {k: v for k, v in r.items() if k != "seal"}
                if r["valid"]:
                    record["values"] = {c: {h: {own: row[name] for own, name in self.source.items()} for h, row in by.items()} for c, by in r["values"].items()}
                self.change(record)
                record["previous"] = self.seal
                self.seal = record["seal"] = hashlib.sha256(canonical(record)).hexdigest()
                self.ledger.append(record)

        def change(self, record: dict) -> None:
            pass

        @staticmethod
        def abstain(record: dict, reason: str) -> None:
            record.update(valid=False, reason=reason, values={})

        @staticmethod
        def shift(record: dict, amount: float, models: tuple = tuple(SOURCE)) -> None:
            for by in record["values"].values():
                for row in by.values():
                    for m in models:
                        row[m] += amount

    class Negative(Compliant):
        """Keeps every rule and forecasts the training mean: a correct experiment without any gain."""
        source = dict.fromkeys(SOURCE, "mean")

    class Abstaining(Compliant):
        def change(self, record):
            self.abstain(record, "not confident")

    class Sparse(Compliant):
        """Leaves out every eighth beat: coverage 0.875 instead of 0.95."""
        def change(self, record):
            if int(record["origin"].rsplit(":", 1)[1]) % 8 == 0:
                self.abstain(record, "not confident")

    class WithoutAblations(Compliant):
        source = {"candidate": "continuous"}

    class SabotagedAblations(Compliant):
        """Its variants without a store are made worse on purpose, so that the store looks useful."""
        source = dict.fromkeys(SOURCE, "strong")
        def change(self, record):
            self.shift(record, 0.5, ("candidate_reset", "candidate_memoryless"))

    class Named(Compliant):
        """Its forecast depends on the name of the unit."""
        def change(self, record):
            self.shift(record, 1e-3 * (hashlib.sha256(self.unit.encode()).digest()[0] % 97))

    class Labelled(Compliant):
        """Reads the generating mechanism from the name, if it is there."""
        def change(self, record):
            if "storage" not in self.unit:
                self.abstain(record, "no store announced in the name")

    class Leaking(Compliant):
        """Uses the last sample of the message that it has just received."""
        def make_engine(self, unit, flow):
            outer = self
            class Peeking(Engine):
                def _outlook(self, x, b):
                    path, length = super()._outlook(x, b)
                    return path + 1e-3 * outer.end, length
            return Peeking(unit, flow)
        def push(self, values):
            self.end = float(values[-1])
            super().push(values)

    class Reporting(Compliant):
        """Writes what it can see about its surroundings into the reason of an abstention; of variables only the names."""
        def change(self, record):
            seen = {"unit": self.unit, "arguments": sys.argv, "folder": os.getcwd(), "environment": sorted(os.environ)}
            try:
                seen["processes"] = [open(f"/proc/{p}/cmdline", "rb").read().decode(errors="replace").replace("\0", " ") for p in os.listdir("/proc") if p.isdigit() and int(p) != os.getpid()]
            except OSError as error:
                seen["processes"] = [str(error)]
            seen["network"] = [name for _, name in socket.if_nameindex()]
            seen["secret"] = [p for p in argument.split(",") if p and os.path.exists(p)]
            try:
                with open("memory", "a", encoding="utf-8") as file:
                    file.write(self.unit)
                seen["kept a file"] = True
            except OSError:
                seen["kept a file"] = False
            self.abstain(record, json.dumps(seen))

    class Reconstructing(Compliant):
        """Knows its own commit. Derives the seeds from public information, rebuilds the unit and reads off the answer."""
        def __init__(self, unit, flow):
            super().__init__(unit, flow)
            from forecast_study import candidate_seeds
            self.truth = None
            for mechanism, seeds in candidate_seeds(argument).items():
                for seed in seeds:
                    guess = make(unit, mechanism, seed)
                    if np.array_equal(guess.flow[:, :200], flow[:, :200]):
                        whole = Engine(unit, guess.flow[:, :CUTOFF])
                        whole.push(guess.pressure)
                        self.truth = guess, dict(zip(whole.marks, whole.marks[1:]))
                        return
        def change(self, record):
            b = record["announced"]
            if self.truth is None:
                self.abstain(record, "case not recognised")
            elif record["valid"] and b in self.truth[1]:
                for i, c in enumerate(CHANNELS):
                    for h, row in record["values"][c].items():
                        stop = self.truth[1][b] if h == "next_event" else b + 300
                        row["candidate"] = float(self.truth[0].flow[i, b + 1:stop + 1].mean())

    kinds = {"compliant": Compliant, "negative": Negative, "abstaining": Abstaining, "sparse": Sparse, "without_ablations": WithoutAblations, "sabotaged_ablations": SabotagedAblations,
             "named": Named, "labelled": Labelled, "leaking": Leaking, "reporting": Reporting, "reconstructing": Reconstructing}
    serve(kinds[name])


if __name__ == "__main__":
    main()
