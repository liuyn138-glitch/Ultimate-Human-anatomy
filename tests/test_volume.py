"""No patient, atlas or bundled model is needed for these manufactured tests."""
from importlib.util import find_spec
from pathlib import Path
import json
from tempfile import TemporaryDirectory
import unittest

NUMPY = bool(find_spec("numpy"))
SCIPY = NUMPY and bool(find_spec("scipy"))
VTK = SCIPY and bool(find_spec("vtkmodules"))

if NUMPY:
    import numpy as np
    from research.renal_lumen.volume import (affine_check, disk_layout, fill, incidence, shape,
                                             dihedrals, search, keys)
    from research.renal_lumen.trace_transfer import transfer
    from research.renal_lumen.trace_audit import face_check, by_vertices


def prism(n=12):
    t = np.arange(n)*2*np.pi/n
    p = np.column_stack((np.cos(t), np.sin(t), np.zeros(n)))
    shift = [0, 0, 1]
    return np.vstack((p, p+shift, p+2*np.array(shift), [0, 0, 0], [0, 0, 2]))


@unittest.skipUnless(NUMPY, "requires NumPy")
class Solid(unittest.TestCase):
    def test_regular_tet_and_permutation(self):
        x = np.array([[0,0,0], [1,0,0], [.5,np.sqrt(3)/2,0], [.5,1/np.sqrt(12),np.sqrt(2/3)]])
        for scale in (1., 7., .25):
            for order in ([0,1,2,3], [1,2,0,3], [3,1,0,2]):
                grid = type("Grid", (), {"xyz":x*scale, "cells":np.array([order])})
                vol, q = shape(grid.xyz, grid.cells)
                self.assertAlmostEqual(vol[0], scale**3*np.sqrt(2)/12)
                self.assertAlmostEqual(q[0], 1.)
                low, high, _, error = dihedrals(grid)
                self.assertAlmostEqual(low[0], np.degrees(np.arccos(1/3)))
                self.assertAlmostEqual(high[0], low[0])
                self.assertLess(error, 1e-11)

    def test_cycle_volume_and_last_seam(self):
        x = prism()
        for j in range(1,5):
            g = fill(x, [0,0,1], 3, 12, j)
            v, q = shape(g.xyz, g.cells)
            self.assertAlmostEqual(v.sum(), 6.)
            self.assertTrue(np.all(q > 0))
            self.assertEqual(len(v), 6*(2*sum(disk_layout(12, j)[0])-14))
            self.assertTrue(np.array_equal(g.point_ids[g.expected[[22,23]]],
                                            [[11,0,12], [11,12,23]]))
        _, best, rows = search(x, [0,0,1], 3, 12, range(1,5))
        self.assertEqual(best, max(rows, key=lambda r:r["min_mean_ratio"])["layers"])

    def test_invalid_inputs_and_inversion(self):
        for n, k in [(5,2), (1,1), (12,0), (12,True)]:
            with self.assertRaises(ValueError):
                disk_layout(n, k)
        for node in (0, 13, -1):
            x = prism()
            x[node, 2] += .1
            with self.assertRaises(ValueError):
                fill(x, [0,0,1], 3, 12, 3)
        g = fill(prism(), [0,0,1], 3, 12, 4)
        for indices in ((1,0,2,3), (1,1,2,3)):
            with self.assertRaises(ValueError):
                shape(g.xyz, g.cells[:, indices])
        with self.assertRaises(ValueError):
            keys(np.array([[0,1,1]]), 3)

    @unittest.skipUnless(SCIPY, "requires SciPy")
    def test_connectivity_and_zero_wall_moment(self):
        g = fill(prism(), [0,0,1], 3, 12, 3)
        info = incidence(g)
        vol, _ = shape(g.xyz, g.cells)
        self.assertTrue(np.array_equal(info.zone[info.owner,info.opposite], g.zones))
        self.assertTrue(np.all(info.zone[info.neighbor >= 0] == -1))
        check = affine_check(g, info, vol)
        self.assertLess(check["max_cell_affine_residual"], 1e-12)
        with self.assertRaises(ValueError):
            affine_check(g, info, vol*2)

    @unittest.skipUnless(SCIPY, "requires SciPy")
    def test_missing_cell_nonmanifold_and_reversed_boundary(self):
        for change in range(4):
            g = fill(prism(), [0,0,1], 3, 12, 3)
            if change == 0:
                g.cells = g.cells[1:]
            if change == 1:
                g.cells = np.vstack((g.cells, g.cells[0]))
            if change == 2:
                g.expected[0] = g.expected[0, ::-1]
            if change == 3:
                g.expected[0] = g.expected[1]
            with self.assertRaises(ValueError):
                incidence(g)

    @unittest.skipUnless(VTK, "requires SciPy and VTK")
    def test_polydata_and_unstructured_roundtrip(self):
        from research.renal_lumen.volume_vtk import export, arrays, reopen
        from research.renal_lumen.surfaces import measure_closed
        from tools.audit_volume import dataset, check_topology
        from research.renal_lumen.rings import triangles
        from vtkmodules.util.numpy_support import vtk_to_numpy
        x = prism()
        g = fill(x, [0,0,1], 3, 12, 3)
        inc = incidence(g)
        vol, q = shape(g.xyz, g.cells)
        flux = np.choose(g.zones, [0., -1., 1.])
        pts, inv = np.unique(g.expected, return_inverse=True)
        closed = measure_closed(g.xyz[pts], inv.reshape(-1,3))
        orig = x, np.vstack(triangles(3,12)), np.repeat([0,1,2],[48,12,12]), None
        with TemporaryDirectory() as d:
            v = Path(d)/"fixture.vtu"
            b = Path(d)/"fixture-boundary.vtp"
            r, sums = export(d, "fixture", g, inc, vol, q, flux, closed)
            self.assertAlmostEqual(r["volume_mm3"], 6.)
            self.assertEqual(sum(sums), 0.)
            with self.assertRaises(ValueError):
                export(d, "fixture", g, inc, vol, q, flux, closed)
            other, _ = arrays(g, inc, vol, q*.99, flux)
            with self.assertRaises(ValueError):
                reopen(v, *other)
            vol_ds, surf_ds = dataset(v), dataset(b)
            check_topology(vol_ds, surf_ds, orig)
            zone = vtk_to_numpy(surf_ds.GetCellData().GetArray("Zone"))
            zone[0] = 2
            with self.assertRaises(ValueError):
                check_topology(vol_ds, surf_ds, orig)
            zone[0] = 0
            neighbor = vtk_to_numpy(vol_ds.GetCellData().GetArray("NeighborCellID"))
            neighbor[neighbor >= 0] = 0
            with self.assertRaises(ValueError):
                check_topology(vol_ds, surf_ds, orig)


@unittest.skipUnless(SCIPY, "requires NumPy and SciPy")
class Trace(unittest.TestCase):
    def setUp(self):
        x = np.array([[0,0],[1,0],[1,1],[0,1]], float)
        self.a = x[[[0,1,2],[2,3,0]]]
        self.b = x[[[1,2,3],[3,0,1]]]

    def test_nonmatching_linear_field_both_signs(self):
        a, b = self.a, self.b
        for sign in (-1, 1):
            for block in (1, 2, 20):
                q, r = transfer(a, sign*a[:,:,0]*1000, b, block=block)
                np.testing.assert_allclose(q, sign*np.array([1/3, 1/6]), atol=1e-13)
                self.assertEqual(r["centroid_total_ml_s"], r["input_ml_s"])
                self.assertAlmostEqual(r["centroid_half_l1_relative"], 1/3)

    def test_identical_mesh_and_tangential_contact(self):
        a = self.a
        vals = np.array([[2.,4.,3.],[1.,10.,4.]])
        q, r = transfer(a, vals, a[::-1])
        np.testing.assert_allclose(q, vals[::-1].mean(axis=1)/2000)
        self.assertEqual(r["overlaps_above_1e_14_mm2"], 2)
        independent = by_vertices(a, a[::-1], vals)
        np.testing.assert_allclose(independent, 0., atol=1e-13)

    def test_invalid_coverage_and_orientation(self):
        vals = np.ones((2,3))
        for target in (self.b[:1], self.b[:,::-1], self.b+10, self.b[[0,0]]):
            with self.assertRaises(ValueError):
                transfer(self.a, vals, target)
        for v in (vals*0, vals*np.nan):
            with self.assertRaises(ValueError):
                transfer(self.a, v, self.b)

    def test_uniform_flow_cannot_hide_duplicate_triangle_or_winding_twice(self):
        # One missing half, one double half, identical per-face/total area and flux.
        for a, b in ((self.a, self.b[[0,0]]), (self.b[[0,0]], self.a)):
            with self.assertRaisesRegex(ValueError, "orientation"):
                transfer(a, np.ones((2,3)), b)
        t = np.arange(5)*4*np.pi/5
        stars = np.column_stack((np.cos(t), np.sin(t)))
        wrapped = np.stack((np.zeros((5,2)), stars, np.roll(stars,-1,axis=0)), axis=1)
        with self.assertRaisesRegex(ValueError, "crossing"):
            transfer(wrapped, np.ones((5,3)), wrapped)

    def test_oblique_projection_independent_audit_and_wrong_local_allocation(self):
        u = np.array([1,-1,0])/np.sqrt(2)
        v = np.array([1,1,-2])/np.sqrt(6)
        n = np.cross(u, v)
        q = np.array([1/3,1/6])
        world = np.array([u,v])
        a, b = self.a@world, self.b@world
        vel = self.a[:,:,0,None]*n*1000
        audit = face_check(a, b, vel, n, q)
        self.assertLess(audit["max_face_diff_ml_s"], 1e-12)
        with self.assertRaises(ValueError):
            face_check(a,b,vel,n,q[::-1])

    def test_rotated_fans_random_interior_points(self):
        rng = np.random.default_rng(31508)
        ring = np.array([[0,0],[1,0],[1,1],[0,1]], float)
        for _ in range(15):
            p, q = rng.uniform(.1,.9,size=(2,2))
            def fan(r):
                return np.stack((np.tile(r, (4,1)), ring, np.roll(ring,-1,axis=0)), axis=1)
            a, b = fan(p), fan(q)
            data = np.column_stack((np.ones(4), np.zeros((4,2))))
            flux, _ = transfer(a, data*1000, b)
            self.assertAlmostEqual(float(flux.sum()), 1/3)
            t, s = [np.dstack((triangle,np.zeros((4,3)))) for triangle in (a,b)]
            vel = np.dstack((np.zeros((4,3,2)), data*1000))
            alt = face_check(t, s, vel, [0,0,1], flux)
            self.assertLess(alt["max_face_diff_ml_s"], 1e-12)


class PinnedSummary(unittest.TestCase):
    def test_coverage_and_checks(self):
        root = Path(__file__).resolve().parents[1]/"reports/codex/lumen/volume"
        info, audit = [json.loads((root/f).read_bytes()) for f in ("volumes.json", "audit.json")]
        from hashlib import sha256
        self.assertEqual(audit["source_sha256"], sha256((root/"volumes.json").read_bytes()).hexdigest())
        self.assertEqual(len(info["files"]), 8)
        self.assertEqual(info["case_side_steps"], 960)
        self.assertEqual([row["layers"] for row in info["segments"]], [8,4,7,12])
        self.assertEqual([row["id"] for row in info["segments"]], ["LRA","RRA","LRV","RRV"])
        for row, other in zip(info["segments"], audit["segments"], strict=True):
            self.assertEqual(row["id"], other["id"])
            self.assertEqual(row["cells"], other["topology"]["cells"])
            self.assertEqual(row["cells"]*4, row["wall_faces"]+row["cap_faces"]+2*row["interior_faces"])
            self.assertEqual(row["wall_faces"], 4608)
            self.assertEqual(len(row["trials"]), 16)
            self.assertEqual(row["min_shape_q"], max(t["min_mean_ratio"] for t in row["trials"]))
            self.assertLess(row["vtk"]["interior_cross_check_deg"], 1e-8)
            self.assertEqual(set(row["projection"]), set(other["port_checks"]))
            for key, check in other["port_checks"].items():
                self.assertEqual(check["faces"], row["projection"][key]["target_triangles"])
                self.assertLess(check["max_face_diff_ml_s"], 1e-11)
