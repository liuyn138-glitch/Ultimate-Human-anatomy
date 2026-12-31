import itertools
import unittest

from tools.self_overlap import candidates, extra_touch, intersect, lattice, separating_axis_check


class Intersections(unittest.TestCase):
    face = ((0, 0, 0), (6, 0, 0), (0, 6, 0))

    def assert_class(self, other, expected):
        for a, b in itertools.product(itertools.permutations(self.face), itertools.permutations(other)):
            self.assertEqual(intersect(a, b), expected)
            self.assertEqual(intersect(b, a), expected)
            self.assertEqual(separating_axis_check(a, b), expected is not None)

    def test_interiors_cross(self):
        self.assert_class(((1, 1, -3), (1, 1, 3), (2, 1, 4)), "crossing")

    def test_rational_intervals_and_contacts(self):
        self.assert_class(((0, 2, -1), (4, 2, 0), (9, 2, -3)), "contact")
        self.assert_class(((1, 2, 0), (3, 2, 0), (0, 2, 4)), "edge_contact")
        self.assert_class(((2, 5, -2), (4, 5, 3), (5, 5, -4)), None)
        self.assert_class(((2, 5, 1), (4, 5, 1), (2, 2, 1)), None)

    def test_coplanar(self):
        self.assert_class(((1, 1, 0), (4, 1, 0), (1, 4, 0)), "coplanar")
        self.assert_class(((5, 2, 0), (6, 1, 0), (6, 4, 0)), None)
        self.assert_class(((6, 0, 0), (7, 1, 0), (2, 6, 0)), "contact")
        self.assertTrue(extra_touch(self.face, ((0, 0, 0), (3, 0, 0), (4, -1, 0))))
        self.assertFalse(extra_touch(self.face, ((0, 0, 0), (-3, 0, 0), (-4, -1, 0))))

    def test_decimal_lattice_and_degenerate(self):
        lines = [b"# not a vertex", b"v 0.001 -7e-8 10", b"v 1 0 1", b"v 2 0 2"]
        self.assertEqual(lattice(lines, [1, 2, 3])[0], (100000, -7, 1000000000))
        with self.assertRaises(ValueError):
            intersect(self.face, ((1, 0, 1), (2, 0, 2), (3, 0, 3)))

    def test_broad_phase_matches_all_pairs(self):
        try:
            import numpy as np
        except ImportError:
            self.skipTest("optional NumPy for the offline screening tool")
        rng = np.random.default_rng(111)
        for n in (1, 2, 3, 5, 31, 32, 33, 105):
            xyz = rng.integers(-5, 6, size=(n*3, 3)).astype(float)
            f = np.arange(3*n).reshape(n, 3)
            lo, hi = xyz[f].min(1), xyz[f].max(1)
            all_pairs = {(i, j) for i, j in itertools.combinations(range(n), 2)
                         if (lo[i] <= hi[j]).all() and (lo[j] <= hi[i]).all()}
            found = [tuple(sorted((i, j))) for a, b in candidates(xyz, f, limit=8) for i, j in zip(a,b)]
            self.assertEqual(len(found), len(all_pairs))
            self.assertEqual(set(found), all_pairs)
