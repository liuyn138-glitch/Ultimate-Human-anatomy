"""Tests for the fault-injection campaign itself."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import fault_injection as fi
from check import CODES
from dataset import read_csv, sha256
from spec import CASES, DRIVE

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"


class Campaign(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before = {p.name: sha256(p) for p in sorted(EXAMPLES.iterdir())}
        cls.result = fi.run(EXAMPLES / "renal.csv", EXAMPLES / "summary.json")
        cls.by_id = {r["id"]: r for r in cls.result["records"]}

    def test_every_fault_is_detected_with_its_expected_codes(self):
        for record in self.result["records"]:
            if record["expected"] == "DETECT":
                with self.subTest(fault=record["id"]):
                    self.assertEqual(record["exit_status"], 1)
                    self.assertEqual(record["missing_codes"], [])

    def test_no_false_positives(self):
        for record in self.result["records"]:
            if record["expected"] == "ACCEPT":
                with self.subTest(control=record["id"]):
                    self.assertEqual((record["exit_status"], record["observed_codes"]), (0, []))
        self.assertGreater(self.by_id["control_zero_balance"]["warnings"], 0)

    def test_assignment_categories_are_covered(self):
        self.assertLessEqual(set(fi.REQUIRED_CATEGORIES), set(self.result["categories"]))

    def test_originals_are_untouched(self):
        self.assertTrue(self.result["originals_untouched"])
        self.assertEqual(self.before, {p.name: sha256(p) for p in sorted(EXAMPLES.iterdir())})

    def test_conservation_alone_misses_self_consistent_errors(self):
        """Why the reference solution is needed: these faults balance perfectly."""
        for name in ("phase_cosine", "phase_1deg", "shift_all_one_step", "amplitude_changed"):
            seen = self.by_id[name]["seen_by"]
            self.assertFalse(seen["rebuilt_conservation"] or seen["mean_flow"], name)
            self.assertTrue(seen["discrete_reference"], name)

    def test_outflow_check_is_blind_to_resistance_exchange(self):
        observed = self.by_id["swapped_rp_rd"]["observed_codes"]
        self.assertNotIn("E_QOUT_DISCRETE", observed)
        self.assertNotIn("E_MEAN_FLOW", observed)

    def test_diagnoses_name_the_root_cause(self):
        for name, fragment in (("swap_labels", "左右标签互换"), ("pressure_kpa", "kPa"), ("flow_l_min", "L/min"),
                               ("wrong_compliance", "反推的 c = 0.1"), ("shift_all_one_step", "移动 -1 步"),
                               ("phase_1deg", "+1.0000°")):
            self.assertIn(fragment, "；".join(self.by_id[name]["diagnoses"]), name)

    def test_detection_limits_bracket_the_tolerance(self):
        for limit in self.result["detection_limits"]:
            self.assertTrue(limit["monotone"])
            self.assertGreaterEqual(limit["largest_accepted"], 1e-11)
            self.assertLessEqual(limit["smallest_rejected"], 1e-7)

    def test_report_and_json(self):
        text = fi.render(self.result)
        for mutation in fi.FAULTS + fi.CONTROLS:
            self.assertIn(mutation.id, text)
        json.dumps(self.result, allow_nan=False)


class Harness(unittest.TestCase):
    def test_identifiers_unique_and_codes_known(self):
        ids = [m.id for m in fi.FAULTS + fi.CONTROLS]
        self.assertEqual(len(ids), len(set(ids)))
        for mutation in fi.FAULTS:
            self.assertTrue(mutation.expected, mutation.id)
            self.assertLessEqual(set(mutation.expected), set(CODES), mutation.id)

    def test_harness_reports_an_undetected_fault(self):
        """The harness itself must fail when a 'fault' changes nothing."""
        rows = read_csv(EXAMPLES / "renal.csv").rows
        summary = json.loads((EXAMPLES / "summary.json").read_text(encoding="utf-8"))
        fake = fi.Mutation("noop", "test", "", "", ("E_MEAN_FLOW",), fi.identity)
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(fi.execute(fake, rows, summary, Path(d) / "x")["result"], "FAIL")

    def test_defective_solvers_are_really_different_schemes(self):
        bed, dp = CASES["symmetric"]["L"], fi.drive_samples()
        good = fi.march(bed, dp)
        for scheme in ("forward", "trapezoid"):
            other = fi.march(bed, dp, scheme)
            self.assertAlmostEqual(other[-1], fi.march(bed, dp, scheme, x0=other[-1])[-1], places=10)
            self.assertGreater(max(abs(a - b) for a, b in zip(good, other)), 0.05)
        self.assertEqual(len(dp), 240)
        self.assertAlmostEqual(dp[59], DRIVE.mean + DRIVE.amplitude, places=12)


if __name__ == "__main__":
    unittest.main()
