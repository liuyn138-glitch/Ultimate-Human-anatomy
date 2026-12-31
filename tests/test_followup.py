"""Regression tests for the storage/geometry distinction and slow periodic beds."""
import unittest

from hh.renal import Bed, cycle
from tools.topology import topology
from tools.source_duplicates import PAIRS, groups


class Topology(unittest.TestCase):
    v = [(0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1)]
    f = [[0, 2, 1], [0, 1, 3], [1, 2, 3], [2, 0, 3]]

    def test_duplicate_positions_and_exact_comparison(self):
        split = self.f[:3] + [[4, 5, 6]]
        vertices = self.v + [self.v[i] for i in self.f[-1]]
        stats = topology(vertices, split)
        self.assertEqual(stats, topology(self.v, self.f))
        self.assertEqual((stats["components"], stats["boundary_edges"], stats["euler"]), (1, 0, 2))
        vertices[5] = (1e-14, 0, 0)
        self.assertEqual(topology(vertices, split)["boundary_edges"], 4)

    def test_only_confirmed_source_pairs(self):
        inv = {fj: {"signature": i} for i, pair in enumerate(sorted(PAIRS)) for fj in pair}
        self.assertEqual(set(groups(inv)), PAIRS)
        with self.assertRaises(ValueError):
            groups({**inv, "FJ3145": {"signature": 0}})
        del inv["FJ1846"]
        with self.assertRaises(ValueError):
            groups(inv)

    def test_real_opening_collapse_and_orientation(self):
        self.assertEqual(topology(self.v, self.f[:3])["boundary_edges"], 3)
        self.assertEqual(topology(self.v, self.f + [self.f[0]])["multi_face_edges"], 3)
        reversed_face = self.f[:3] + [self.f[-1][::-1]]
        self.assertEqual(topology(self.v, reversed_face)["misoriented_pairs"], 3)
        collapsed = topology(self.v + [self.v[0]], [[0, 4, 1]])
        self.assertEqual((collapsed["collapsed_faces"], collapsed["components"], collapsed["unreferenced"]), (1, 0, 4))


class SlowBed(unittest.TestCase):
    def test_long_relaxation_dc(self):
        for c in (1e4, 1e7, 1e10, 1e13):
            with self.subTest(c=c):
                rows, stats = cycle(Bed(c=c), amplitude=0)
                self.assertLess(max(abs(r["pc_mmHg"] - 77) for r in rows), 1e-10)
                self.assertLess(stats["max_abs_balance_ml_s"], 1e-10)

    def test_long_relaxation_sine(self):
        for c in (1., 1e4, 1e7, 1e10, 1e13):
            with self.subTest(c=c):
                rows, stats = cycle(Bed(c=c))
                self.assertAlmostEqual(stats["mean_in"], 9, places=10)
                self.assertAlmostEqual(stats["mean_out"], 9, places=10)
                self.assertLess(stats["max_abs_balance_ml_s"], 1e-9)
                self.assertLess(stats["periodic_error_mmHg"], 1e-10)
                self.assertGreater(max(r["storage_ml_s"] for r in rows), 7.)
