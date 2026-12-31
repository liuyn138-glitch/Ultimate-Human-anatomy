"""Planar overlap fixtures and the numerical record of the RRV counterexample."""
import unittest
from importlib.util import find_spec

try:
    import numpy as np
except ImportError:
    np = None


@unittest.skipUnless(np is not None, "planar checks require NumPy")
class CapOverlap(unittest.TestCase):
    def setUp(self):
        self.box = np.array([[-1., -1.], [1., -1.], [1., 1.], [-1., 1.]])

    def check(self, a, b, area, crossings, loops):
        from research.renal_lumen.overlap import exact_intersection, fan_intersection
        for p, q in [(a, b), (b, a)]:
            r = exact_intersection(p, q)
            self.assertAlmostEqual(r["area_mm2"], area, places=10)
            self.assertAlmostEqual(fan_intersection(p, q), area, places=10)
            self.assertEqual(len(r["crossings_mm"]), crossings)
            self.assertEqual(len(r["overlap_mm"]), loops)

    def test_containment_separation_and_transverse_square(self):
        self.check(self.box, self.box * .75, 2.25, 0, 1)
        self.check(self.box, self.box + [3., 0.], 0., 0, 0)
        self.check(self.box, self.box + [.5, .25], 1.5 * 1.75, 2, 1)

    def test_rotated_square_eight_crossings_and_rigid_translation(self):
        q = np.array([[0., -1.5], [1.5, 0.], [0., 1.5], [-1.5, 0.]])
        self.check(self.box, q, 3.5, 8, 1)
        self.check(self.box + [123., -934.], q + [123., -934.], 3.5, 8, 1)

    def test_multiple_components(self):
        from research.renal_lumen.overlap import exact_intersection
        u = np.array([[0., 0.], [3., 0.], [3., 3.], [2., 3.],
                      [2., 1.], [1., 1.], [1., 3.], [0., 3.]])
        r = exact_intersection(u, self.box * [2., .25] + [1.5, 2.])
        self.assertEqual(r["area_mm2"], 1.)
        self.assertEqual(len(r["overlap_mm"]), 2)
        self.assertEqual(len(r["crossings_mm"]), 8)

    def test_touches_collinearities_and_negative_winding_fail(self):
        from research.renal_lumen.overlap import exact_intersection
        for b in (self.box + [2., 2.], self.box + [2., 0.], self.box[::-1], self.box):
            with self.assertRaises(ValueError):
                exact_intersection(self.box, b)

    @unittest.skipUnless(find_spec("vtkmodules"), "VTK entry point required for cap generation")
    def test_wrong_owner_and_full_containment_on_an_open_disc(self):
        from tools.paired_contacts import Surface
        from tools.screen_caps import conflicts
        from research.renal_lumen.rings import triangles
        xyz = np.vstack((np.c_[self.box, np.zeros(4)], np.c_[self.box, np.full(4, 4.)],
                         [0., 0., 0.], [0., 0., 4.]))
        solid = Surface(xyz, np.vstack(triangles(2, 4)))
        patch = Surface(np.array([[0., 0., 1.], [.25, .5, 1.], [-.25, .5, 1.]]),
                        np.array([[0, 1, 2]]))
        self.assertFalse(conflicts(patch, {"a": solid}, "a"))
        self.assertEqual(conflicts(patch, {"a": solid}, "b")["a"]["state"], "inside")
        outside = Surface(patch.xyz + [4., 0., 0.], np.array([[0, 1, 2]]))
        self.assertEqual(conflicts(outside, {"a": solid}, "a")["a"]["state"], "outside")
