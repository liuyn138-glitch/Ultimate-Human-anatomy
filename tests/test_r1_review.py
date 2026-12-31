"""Producer checks independent of the reference implementation."""
import cmath
import json
import math
import unittest
from tools.recheck_regulation import REFERENCE, audit, first_boundary, flows, fold, pulse


class RegulationReview(unittest.TestCase):
    def test_algebraic_reference_and_extreme_positive_rp(self):
        for rp in (2, 4, 40000):
            self.assertAlmostEqual(flows(90, rp, 0, 0), 90/(8+rp), delta=2e-14)
        self.assertAlmostEqual(flows(90, 2), 9., delta=1e-12)
        self.assertTrue(7.5 < flows(90, 4) < 9)
        for rp in (0., -1., math.inf, math.nan):
            with self.assertRaises(ValueError):
                flows(90, rp)

    def test_linear_boundary_from_full_determinant(self):
        result = first_boundary()
        s = 2j*math.pi/result["period_s"]
        # Determinant of the three-state linearisation, before eliminating m,w.
        z = result["gain"] * cmath.exp(-s*10)
        det = (.12*s+.625)*(2*s+1)*(8*s+1+z)-.0625*(8*s+1)-.125*z*(2*s+1)
        self.assertLess(abs(det), 1e-12)
        self.assertTrue(22 < result["delay_s"] < 22.2)

    def test_global_fold_satisfies_derivative(self):
        v = fold()
        g, y = v["gain"], v["x_mmHg"]/72
        t = math.tanh(g*(y-1)/3)
        m1 = g*(1-t*t)
        m2 = -2*g*t*m1/3
        self.assertLess(abs(1+.25*math.exp(-3*t)*(1-y*m1)), 1e-12)
        self.assertLess(abs(y*m1*m1-2*m1-y*m2), 1e-12)

    def test_no_invalid_pulse_lengths(self):
        for args in ((2,240,-2),(2,0,300),(2,60.5,20),(0,120,30)):
            with self.assertRaises(ValueError):
                pulse(*args)

    def test_published_reference_science(self):
        # The separately regenerated file is compared by the CLI, not here.
        report = audit(REFERENCE)
        self.assertEqual(report["max_replay_abs_difference"], 0)
        self.assertTrue(report["synthetic"])
        self.assertEqual(len(json.loads(REFERENCE.read_bytes())["experiments"]), 11)
