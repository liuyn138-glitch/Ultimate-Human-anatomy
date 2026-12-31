"""Analytical volumes, ordering failures and tracking on geometric fixtures only."""
import unittest

try:
    import numpy as np
except ImportError:
    np = None


@unittest.skipIf(np is None, "NumPy required for geometry")
class PairedPlanes(unittest.TestCase):
    def setUp(self):
        from research.renal_lumen.cuts import Mesh
        from research.renal_lumen.rings import triangles
        xy = np.array([[-1., -1.], [1., -1.], [1., 1.], [-1., 1.]])
        xyz = np.vstack((np.c_[xy, np.zeros(4)], np.c_[xy, np.full(4, 6.)],
                         [0., 0., 0.], [0., 0., 6.]))
        self.mesh = Mesh("prism", xyz, np.vstack(triangles(2, 4)), np.arange(1, 11))
        self.z = np.array([0., 0., 1.])

    def end(self, z, slope=0, beta=0, offset=0):
        from research.renal_lumen.cuts import section
        from research.renal_lumen.pairing import Plane, endpoint
        p = Plane.create(np.array([0., 0., z]) + offset, [slope, beta, 1.])
        r = section(self.mesh, p.origin, p.axis)
        return endpoint(self.mesh, p, {"area_mm2": r.area, "centroid_mm": r.center,
                                      "coordinates_mm": r.xyz})

    def test_cut_volume_and_plane_reversal(self):
        from research.renal_lumen.pairing import Plane, below_volume
        for z, slope, beta in [(1.2, .25, -.1), (4., -.7, .3), (2.5, 0, 0)]:
            e = self.end(z, slope, beta)
            self.assertAlmostEqual(e.below, 4 * z)
            self.assertAlmostEqual(e.area, 4 * np.sqrt(1 + slope**2 + beta**2))
            inv = Plane.create(e.plane.origin, -e.plane.axis)
            self.assertAlmostEqual(below_volume(self.mesh, inv), 4 * (6 - z))
        for z, vol in [(-2., 0.), (7., 24.)]:
            self.assertAlmostEqual(below_volume(self.mesh, Plane.create([0, 0, z], self.z)), vol)

    def test_corner_tetrahedron_and_translation(self):
        from research.renal_lumen.pairing import Plane, below_volume
        for t in [np.zeros(3), np.array([-90., 51., 1118.])]:
            self.mesh.xyz += t
            # At (-1,-1,0) the three cut legs have length 0.5 along perpendicular axes.
            plane = Plane.create(t + [-1, -1, .5], [1, 1, 1])
            self.assertAlmostEqual(below_volume(self.mesh, plane), .5**3 / 6, places=11)
            self.assertAlmostEqual(self.end(2.3, .3, .2, t).below, 9.2, places=10)

    def test_analytic_plane_family_and_volume(self):
        from research.renal_lumen.pairing import family, ordered
        a, b = self.end(1, .2, .1), self.end(5, -.3, .4)
        self.assertAlmostEqual(ordered(self.mesh, a, b), (4 - .5 - .3) / np.sqrt(1.25))
        weights = np.linspace(0, 1, 11)
        p, n, norm = family(a.plane, b.plane, weights)
        self.assertTrue((norm > 0).all())
        for t, origin, axis in zip(weights, p, n, strict=True):
            projected = (self.mesh.xyz - origin) @ axis
            combined = ((1 - t) * a.plane.signed(self.mesh.xyz) +
                        t * b.plane.signed(self.mesh.xyz))
            np.testing.assert_allclose(combined, projected, atol=1e-14)
        self.assertAlmostEqual(b.below - a.below, 16.)

    def test_oblique_closed_caps_and_containment(self):
        from research.renal_lumen.pairing import tube
        from research.renal_lumen.intersections import screen, relation
        a, b = self.end(1., .2), self.end(4., 0, -.2)
        shape, q = tube(self.mesh, a, b, stations=9, samples=48)
        self.assertFalse(screen(*shape))
        self.assertEqual(relation(shape, (self.mesh.xyz, self.mesh.faces))["state"],
                         "first_inside_second")
        self.assertAlmostEqual(q["reference_mm3"], 12.)
        self.assertLess(abs(q["relative_volume_change_from_scaled_source"]), .02)
        with self.assertRaisesRegex(ValueError, "axial"):
            tube(self.mesh, a, b, baseline=True)

    def test_reversed_intersecting_and_tangent_endpoints(self):
        from research.renal_lumen.pairing import ordered
        for a, b in [(self.end(4), self.end(3)),
                     (self.end(3, .3), self.end(3.2, -.3)),
                     (self.end(2, .25), self.end(2.5, -.25)),
                     (self.end(2), self.end(2))]:
            with self.assertRaisesRegex(ValueError, "unordered"):
                ordered(self.mesh, a, b)

    def test_bad_values_and_changed_source_rejected(self):
        from research.renal_lumen.pairing import Plane, family, endpoint, below_volume
        for x in ([np.nan, 0, 1], [0, 0], [0, 0, 0], [0, np.inf, 1]):
            with self.assertRaises(ValueError):
                Plane.create([0, 0, 2], x)
        a, b = self.end(1).plane, self.end(5).plane
        for w in ([.1, 1.1], [-.3], [float("nan")], [], [[.3]]):
            with self.assertRaises(ValueError):
                family(a, b, w)
        with self.assertRaisesRegex(ValueError, "trace mismatch"):
            endpoint(self.mesh, a, {"area_mm2": 0.1})
        with self.assertRaisesRegex(ValueError, "vertex"):
            below_volume(self.mesh, Plane.create([0., 0., 0.], self.z))

    def test_menu_and_replay_contract(self):
        from research.renal_lumen.pairing import MENU
        self.assertEqual(len(set(MENU)), 15)
        self.assertEqual(MENU[0], ("base", 0))
        self.assertEqual(MENU[1], ("shift_mm", -2))
        self.assertEqual(MENU[-1], ("tilt_v_deg", 10))

    def test_second_detector_and_ambiguous_ray(self):
        from tools.paired_contacts import Surface, classify, ray, integer
        x, f = self.mesh.xyz, self.mesh.faces
        outer = Surface(x, f)
        inner = Surface(x * .5 + [0., 0., 1.5], f)
        self.assertEqual(classify(inner, outer)[:2], ("first_inside_second", 0))
        self.assertEqual(classify(outer, inner)[:2], ("second_inside_first", 0))
        # From the centre of the inner end cap towards the vertex of a source fan.
        self.assertIsNone(ray(inner, outer, 8, 2))
        for offset, state in [(2.01, "separate"), (2., "intersect"), (1.85, "intersect")]:
            test = classify(outer, Surface(x + [offset, 0., .5], f))
            self.assertEqual(test[0], state)
            self.assertEqual(test[1] > 0, state == "intersect")
        self.assertNotEqual(integer(1.), integer(np.nextafter(1., 2.)))
        with self.assertRaises(ValueError):
            integer(2.**-101)

    def test_cartesian_candidates_against_brute_force(self):
        from tools.paired_contacts import Surface, blocks
        x, f = self.mesh.xyz, self.mesh.faces
        a = Surface(x, f)
        b = Surface(x + [.35, 0, -.15], f)
        actual = {(i, j) for ii, jj in blocks(a, b) for i, j in zip(ii, jj, strict=True)}
        expected = {(i, j) for i in range(len(f)) for j in range(len(f))
                    if (a.low[i] <= b.high[j]).all() and (a.high[i] >= b.low[j]).all()}
        self.assertTrue(expected)
        self.assertEqual(actual, expected)

    def test_vtk_rotating_slice_prism(self):
        try:
            from vtkmodules.util.numpy_support import numpy_to_vtk, numpy_to_vtkIdTypeArray
            from vtkmodules.vtkCommonCore import vtkPoints
            from vtkmodules.vtkCommonDataModel import vtkCellArray, vtkPolyData
        except ImportError:
            self.skipTest("VTK required for this cross-check")
        from tools.paired_volume import volume
        pts = vtkPoints()
        pts.SetData(numpy_to_vtk(self.mesh.xyz, deep=True))
        cells = vtkCellArray()
        cells.SetData(numpy_to_vtkIdTypeArray(np.arange(len(self.mesh.faces) + 1, dtype=np.int64) * 3, deep=True),
                      numpy_to_vtkIdTypeArray(self.mesh.faces.ravel(), deep=True))
        solid = vtkPolyData()
        solid.SetPoints(pts)
        solid.SetPolys(cells)
        a, b = self.end(1., .2, .1).plane, self.end(5., -.3, .4).plane
        for offset in [np.zeros(3), np.array([.12, .24, -.024])]:
            # Shift the outlet origin along its own plane without changing the cut.
            tangent = offset - (b.axis @ offset) * b.axis
            swept, calls = volume(solid, self.mesh.xyz, (a.origin, a.axis),
                                  (b.origin + tangent, b.axis), 12)
            self.assertEqual(calls, 12)
            self.assertAlmostEqual(swept, 16., places=10)

    def test_support_plane_and_contact_bracket(self):
        from tools.rrv_support import cap_test, limit
        from research.renal_lumen.pairing import Plane
        v = np.array([.2, .1, 1.])
        plane = Plane.create([0., 0., 9.], v)
        h, k, gap = limit(plane, self.z, self.mesh)
        self.assertEqual(k, 6)
        self.assertAlmostEqual(h, -2.7)
        self.assertAlmostEqual(gap, .2 / np.linalg.norm(v))
        with self.assertRaisesRegex(ValueError, "nonunique"):
            limit(Plane.create([0., 0., 9.], self.z), self.z, self.mesh)
        self.assertAlmostEqual(cap_test(self.mesh.xyz[:4], [.25, 0., 0.], self.z), .75)
        for bad in ([0., 0., .1], [1.1, 0., 0.], [1., 1., 0.]):
            with self.assertRaises(ValueError):
                cap_test(self.mesh.xyz[:4], bad, self.z)
