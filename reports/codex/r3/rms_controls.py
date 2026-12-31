"""Check intersection logic without any archive."""
from fractions import Fraction as F
import unittest

from rms_audit import interval, overlap, sum_sq


class TestDenominator(unittest.TestCase):
    def test_strictly_between_integers(self):
        a, b, x, y = overlap([(F(11, 5), F(27, 10)), (F(12, 5), F(13, 5))])
        self.assertLess(a, b)
        self.assertGreater(x, y)

    def test_disjoint(self):
        a, b, x, y = overlap([(F(20), F(29)), (F(30), F(32))])
        self.assertGreater(a, b)
        self.assertGreater(x, y)

    def test_closed(self):
        self.assertEqual(overlap([(1, 3), (3, 9)])[2:], (3, 3))
        value = F(9, 10)
        a, b = interval((value+F(1, 200))**2*24, value)
        self.assertEqual(a, 24)
        self.assertGreater(b, 24)

    def test_small(self):
        for v in (F(1, 200), F(1, 400), F(0)):
            with self.assertRaises(ValueError):
                interval(F(1), v)

    def test_pressure_normalization(self):
        x, y = list(map(F, [3, 4, 5])), list(map(F, [2, 5, 8]))
        self.assertEqual(sum_sq(x, y, True), 10_000*(F(1, 4)+F(1, 25)+F(9, 64)))
        self.assertEqual(sum_sq(x, y, False), 10_000*F(11, 64))


if __name__ == "__main__":
    unittest.main(verbosity=2)
