"""Fixed synthetic controls for the supplementary archive checks."""
from decimal import Decimal as D
from fractions import Fraction as F
import unittest

from window_audit import absolute, bounds, interval, measures, parse, window


class Windows(unittest.TestCase):
    @staticmethod
    def series(numbers):
        return tuple(tuple(map(D, numbers)) for _ in range(4))

    def test_periodic_agreement(self):
        sig = self.series("31953195")
        self.assertEqual(window((0, sig), 4, 0, 3, True, True), window((0, sig), 4, 0, 3, True, False))

    def test_nonperiodic_shift(self):
        sig = self.series("312598")
        ref = self.series("3125")
        _, circular = window((0, sig), 4, 0, 2, False, True)
        _, direct = window((0, sig), 4, 0, 2, False, False)
        self.assertEqual(circular[0], tuple(map(D, "2531")))
        self.assertEqual(direct[0], tuple(map(D, "2598")))
        self.assertEqual(measures(circular, ref)["p"]["SYS"], 0)
        self.assertEqual(measures(direct, ref)["p"]["SYS"], 80)
        self.assertGreater(measures(circular, ref)["p"]["RMS"], 0)

    def test_incomplete(self):
        sig = self.series("38317")
        self.assertIsNone(window((0, sig), 4, 0, 2, False, False))
        self.assertIsNotNone(window((0, sig), 4, 0, 2, False, True))
        self.assertIsNone(window((1, sig), 4, 0, 0, False, True))

    def test_one_based_time(self):
        sig = self.series("413236")
        self.assertEqual(window((1, sig), 4, 1, 1, True, False)[0], 3)
        self.assertEqual(window((1, sig), 4, 1, 1, False, False)[0], 2)
        with self.assertRaisesRegex(ValueError, "grid"):
            parse(b"0 1 2 3 4\n0.002 1 2 3 4\n")

    def test_dias_sign_and_scale(self):
        vals = measures(self.series("1256"), self.series("2457"))
        self.assertEqual(vals["p"]["DIAS"], -50)
        self.assertEqual(vals["q"]["DIAS"], -D(100)/7)
        self.assertEqual(vals["dr"]["SYS"], -D(100)/7)
        self.assertEqual(vals["dp"]["MAX"], D(100)*max(D(2)/7, D(1)/7))

    def test_last_digit_and_signed_bounds(self):
        self.assertEqual(bounds(D("1.2300e+1")), (F(24599, 2000), F(24601, 2000)))
        self.assertEqual(absolute((-F(4), F(3))), (0, F(4)))
        x, y = [D("1.00"), D("2.00")], [D("2.000"), D("3.000")]
        lo, hi = interval(x, y, "SYS")
        self.assertLess(lo, -F(100, 3))
        self.assertGreater(hi, -F(100, 3))
        self.assertLess(hi, 0)
        low, high = interval(x, y, "MAX")
        self.assertGreater(low, 0)
        self.assertLess(low, F(100, 3))
        self.assertGreater(high, F(100, 3))

    def test_zero_normalizer(self):
        with self.assertRaisesRegex(ValueError, "positive"):
            interval([D(1)], [D(0)], "MAX")


if __name__ == "__main__":
    unittest.main(verbosity=2)
