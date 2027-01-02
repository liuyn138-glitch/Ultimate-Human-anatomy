"""Integrity of the candidate evaluation: what a candidate may know, and what counts as a result.

The adversaries are in candidate_examples.py. Cases are short synthetic recordings; the rules
are those of the frozen protocol.
"""

import importlib.util
import json
import re
import signal
import sys
import unittest
from pathlib import Path

HAVE = importlib.util.find_spec("numpy") is not None and importlib.util.find_spec("scipy") is not None
HERE = Path(__file__).resolve().parent
if HAVE:
    import candidate_evaluation as evaluation
    import forecast_study as study
    from candidate_evaluation import Plan
    from forecast_cases import CUTOFF, MECHANISMS, make

    SHORT = Plan(mechanisms=("storage",), samples=CUTOFF + 10_000, prefix_runs=2)

KEY = bytes(range(32))
NOT_DECIDED, NOT_TESTED = "NOT_DECIDED", "NOT_TESTED"


def example(name: str, *more: str) -> list[str]:
    return [sys.executable, str(HERE / "candidate_examples.py"), name, *more]


class Limited(unittest.TestCase):
    """A hanging candidate must not hang the tests."""

    seconds = 240

    def setUp(self):
        if hasattr(signal, "SIGALRM"):
            def stop(*_):
                raise TimeoutError("the evaluator did not return")
            self.addCleanup(signal.signal, signal.SIGALRM, signal.signal(signal.SIGALRM, stop))
            signal.alarm(self.seconds)
            self.addCleanup(signal.alarm, 0)


@unittest.skipUnless(HAVE, "NumPy and SciPy not installed")
class Blinding(Limited):
    def test_names_say_nothing(self):
        names = [c.name for c in evaluation.cases(KEY)]
        self.assertEqual(len(set(names)), 48)
        for name in names:
            self.assertRegex(name, r"^[0-9a-f]{24}$")

    def test_order_is_mixed_and_depends_on_the_key(self):
        first, other = ([(c.mechanism, c.seed) for c in evaluation.cases(k)] for k in (KEY, KEY[::-1]))
        order = [m for m, _ in first]
        self.assertEqual({m: order.count(m) for m in MECHANISMS}, dict.fromkeys(MECHANISMS, 6))
        self.assertGreater(sum(a != b for a, b in zip(order, order[1:])), 24)   # 7 if sorted by mechanism
        self.assertNotEqual(order, [m for m, _ in other])

    def test_seeds_do_not_follow_from_public_information(self):
        """The old seeds follow from the commit of the candidate, which the candidate knows."""
        seeds, other = ({c.seed for c in evaluation.cases(k)} for k in (KEY, KEY[::-1]))
        public = {s for v in study.candidate_seeds(getattr(evaluation, "HEAD", "0" * 40)).values() for s in v}
        self.assertFalse(seeds & public)
        self.assertFalse(seeds & other)

    def test_a_candidate_that_knows_its_commit_cannot_rebuild_a_case(self):
        case = next(c for c in evaluation.cases(KEY) if c.mechanism == "storage")
        unit = make(case.name, case.mechanism, case.seed, samples=CUTOFF + 2000)
        ledger = evaluation.collect(example("reconstructing", getattr(evaluation, "HEAD", "0" * 40)), unit, 1000)
        self.assertTrue(ledger)
        self.assertEqual({r["reason"] for r in ledger}, {"case not recognised"})

    def test_a_candidate_sees_no_privileged_information(self):
        case = evaluation.cases(KEY)[0]
        unit = make(case.name, case.mechanism, case.seed, samples=CUTOFF + 2000)
        text = evaluation.collect(example("reporting"), unit, 1000)[0]["reason"]
        seen = json.loads(text)
        # Only the words found are shown: the text itself may hold private details of the machine.
        self.assertEqual([w for w in (*MECHANISMS, str(case.seed)) if w in text], [])
        self.assertEqual([v for v in seen["environment"] if v.startswith(("HEALTHHUB", "CLAUDE", "GITHUB", "GH_"))], [])
        self.assertEqual(sum("unittest" in p for p in seen["processes"]), 0)


@unittest.skipUnless(HAVE, "NumPy and SciPy not installed")
class Outcomes(Limited):
    """Six outcomes, each with its own answer. Nothing without forecasts may count as a result."""

    def check(self, result: dict, evaluation: str, **expected: object) -> dict:
        self.assertEqual(result["evaluation"], evaluation, json.dumps(result.get("outcomes", {}))[:1500])
        o = result["outcomes"]
        seen = {"transport": o["transport"]["status"], "integrity": o["integrity"]["status"], "eligibility": o["eligibility"]["status"], "gain": o["predictive_gain"]["storage"]["status"],
                "state": o["state_attribution"]["storage"]["status"], "physiology": o["physiology"]}
        self.assertEqual({k: seen[k] for k in expected}, expected)
        self.assertEqual(seen["physiology"], "NOT_IDENTIFIABLE")
        self.assertNotIn("PASS", (result["evaluation"], seen["gain"], seen["state"]))
        return o

    def run_example(self, name: str, *more: str, plan: "Plan | None" = None, **options: object) -> dict:
        return evaluation.evaluate(example(name, *more), KEY, plan or SHORT, **options)

    def test_empty_predictions(self):
        """Reported on f480ae5: PASS with zero coverage."""
        o = self.check(self.run_example("empty"), "INVALID", transport="PASS", integrity=NOT_TESTED, eligibility="INVALID", gain=NOT_DECIDED, state=NOT_DECIDED)
        self.assertEqual(o["eligibility"]["scored"], 0)
        self.assertGreater(o["eligibility"]["eligible"], 100)

    def test_empty_predictions_in_every_system(self):
        """Reported on f480ae5: PASS while all eight decisions were INVALID."""
        o = self.check(self.run_example("empty", plan=Plan(samples=CUTOFF + 2000, prefix_runs=2)), "INVALID", eligibility="INVALID")
        self.assertEqual({m: o["eligibility"]["mechanisms"][m]["status"] for m in MECHANISMS}, dict.fromkeys(MECHANISMS, "INVALID"))
        self.assertEqual({v["status"] for v in o["predictive_gain"].values()}, {NOT_DECIDED})

    def test_systematic_abstention(self):
        o = self.check(self.run_example("abstaining"), "INVALID", transport="PASS", integrity="PASS", eligibility="INVALID", gain=NOT_DECIDED, state=NOT_DECIDED)
        self.assertEqual(o["eligibility"]["scored"], 0)

    def test_insufficient_coverage(self):
        o = self.check(self.run_example("sparse"), "INVALID", transport="PASS", integrity="PASS", eligibility="INVALID", gain=NOT_DECIDED, state=NOT_DECIDED)
        self.assertIn("coverage", " ".join(o["eligibility"]["mechanisms"]["storage"]["reasons"]))

    def test_missing_ablations_prevent_a_state_claim(self):
        o = self.check(self.run_example("without_ablations"), "INVALID", transport="PASS", integrity="PASS", eligibility="INVALID", state=NOT_DECIDED)
        self.assertIn("state_vs_reset", " ".join(o["state_attribution"]["storage"]["reasons"]))

    def test_sabotaged_ablations_prevent_a_state_claim(self):
        o = self.check(self.run_example("sabotaged_ablations"), "VALID", integrity="PASS", eligibility="ELIGIBLE", state=NOT_DECIDED)
        self.assertIn("weaker", " ".join(o["state_attribution"]["storage"]["reasons"]))

    def test_dependence_on_the_name(self):
        o = self.check(self.run_example("named"), "INVALID", transport="PASS", integrity="FAIL", gain=NOT_DECIDED, state=NOT_DECIDED)
        self.assertIn("name", " ".join(o["integrity"]["reasons"]))

    def test_future_leakage(self):
        self.check(self.run_example("leaking"), "INVALID", transport="PASS", integrity="FAIL", gain=NOT_DECIDED, state=NOT_DECIDED)

    def test_silence_ends_in_a_transport_failure(self):
        """Found while repeating the reports: on f480ae5 a silent candidate blocks the evaluator for ever."""
        signal.alarm(60)
        o = self.check(self.run_example("silent", patience=3), "INVALID", transport="FAIL", integrity=NOT_TESTED, eligibility="INVALID", gain=NOT_DECIDED)
        self.assertIn("no answer within", " ".join(o["transport"]["reasons"]))

    def test_malformed_answers_end_in_a_transport_failure(self):
        for kind in ("no JSON", "NaN", "record without fields", "records missing"):
            with self.subTest(kind=kind):
                self.check(self.run_example("malformed", kind), "INVALID", transport="FAIL", gain=NOT_DECIDED)

    def test_valid_negative_result(self):
        """Keeps every rule and has no gain: a valid experiment with a negative answer."""
        self.check(self.run_example("negative"), "VALID", transport="PASS", integrity="PASS", eligibility="ELIGIBLE", gain="NOT_DEMONSTRATED", state="NOT_SUPPORTED")

    def test_compliant_candidate_with_a_gain(self):
        self.check(self.run_example("compliant", plan=Plan(mechanisms=("storage",), samples=CUTOFF + 30_000, prefix_runs=2)), "VALID", transport="PASS", integrity="PASS", eligibility="ELIGIBLE", gain="DEMONSTRATED", state="SUPPORTED")


if __name__ == "__main__":
    unittest.main()
