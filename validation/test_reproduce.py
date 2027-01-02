"""The summary of the suite must not call incomplete evidence complete."""

import unittest

from check import FAIL, PASS
from reproduce import readiness

GOOD = {"audit": {"status": PASS}, "unit/test_a": {"status": PASS, "tests": 4, "skipped": 0}}


class Readiness(unittest.TestCase):
    def test_complete_only_if_everything_ran(self):
        self.assertEqual(readiness(GOOD, {}), ("COMPLETE", []))

    def test_each_gap_makes_it_incomplete(self):
        gaps = {"stage not run": (GOOD, {"viewer": "NOT_RUN: pass --viewer"}), "tool missing": (GOOD, {"svzerod": "BLOCKED_TOOL: not supplied"}),
                "stage incomplete": ({**GOOD, "atlas": {"status": "INCOMPLETE"}}, {}), "test skipped": ({**GOOD, "unit/test_b": {"status": PASS, "tests": 3, "skipped": 1}}, {}),
                "no test ran": ({**GOOD, "unit/test_b": {"status": PASS, "tests": 0, "skipped": 0}}, {})}
        for name, (results, blocked) in gaps.items():
            with self.subTest(gap=name):
                state, reasons = readiness(results, blocked)
                self.assertEqual((state, len(reasons)), ("INCOMPLETE", 1))

    def test_a_failure_outweighs_every_gap(self):
        state, reasons = readiness({**GOOD, "r1": {"status": FAIL}}, {"viewer": "NOT_RUN"})
        self.assertEqual(state, "FAILED")
        self.assertEqual(reasons[0], "r1: failed")
        self.assertEqual(len(reasons), 2)


if __name__ == "__main__":
    unittest.main()
