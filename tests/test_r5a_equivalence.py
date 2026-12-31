"""Physics and measurement ambiguity. Synthetic proof only."""
import importlib.util
import unittest

from hh.r5a import Unavailable

HAVE = all(importlib.util.find_spec(n) for n in ("numpy", "scipy"))
if HAVE:
    from tools.r5a.ambiguity import TRUTH, alternative, study, unique


@unittest.skipUnless(HAVE, "requires NumPy and SciPy")
class Ambiguity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.v = study()

    def test_positive_one_tone_without_clock_nuisance(self):
        for k, name in (("Rp", "rp"), ("Rd", "rd"), ("C", "c")):
            self.assertAlmostEqual(self.v["no_delay_one_tone"][k], TRUTH[name], places=10)
        with self.assertRaises(Unavailable):
            unique(80., 1./80, 5.)

    def test_invalid_lowpass_has_no_positive_equivalent_of_this_form(self):
        for invalid in (0, TRUTH["rd"]*TRUTH["c"], .1):
            with self.assertRaises(Unavailable):
                alternative(invalid)

    def test_multi_frequency_equivalence(self):
        self.assertEqual(self.v["transfer_points"], 1002)
        self.assertEqual(len(self.v["lowpass"]), 5)
        for r in self.v["lowpass"]:
            self.assertLess(r["E"], 1.e-12)
            self.assertLess(r["max_abs_DC_ml_s"], 1.e-12)
            self.assertLess(r["max_relative_equations"], 1.e-12)
            self.assertLess(r["max_relative_estimator"], 1.e-12)
            self.assertAlmostEqual(r["Rp"]+r["Rd"], 80.)

    def test_rank_drop_and_second_order_defect(self):
        self.assertEqual(self.v["derivative"]["rank"], 4)
        self.assertLess(self.v["derivative"]["normalized_null_error"], 1.e-12)
        rows = self.v["compensated"]
        self.assertEqual(len(rows), 11)
        self.assertTrue(all(r["E"] > 0 for r in rows))
        self.assertLess(abs(rows[-1]["order"]-2), .001)
