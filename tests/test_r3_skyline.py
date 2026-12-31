"""Preserve a reproducible failure without requiring compilation or the external checkout."""
from importlib.util import find_spec
from pathlib import Path
import tempfile
import unittest

if find_spec("numpy") and find_spec("scipy"):
    import numpy as np
    from tools.r3 import skyline


@unittest.skipUnless(find_spec("numpy") and find_spec("scipy"), "requires NumPy and SciPy")
class SkylineCase(unittest.TestCase):
    def test_unsymmetric_storage_and_bad_capture(self):
        raw = b"0,0,4,5\n1,1,7,6\n0,1,2,3\n"
        a, b, first, n = skyline.assemble(raw, 2)
        self.assertEqual(n, 3)
        self.assertEqual(a.tolist(), [[4., 2.], [3., 7.]])
        self.assertEqual(b.tolist(), [5., 6.])
        self.assertIsNone(skyline.rejection(a, first))
        self.assertEqual(skyline.rejection(np.array([[0., 1.], [1., 2.]]), first)["index"], 0)
        for bad in (raw+raw, b"0,0,1,1\n", raw.replace(b",4,", b",NaN,"),
                    raw.replace(b"0,1,", b"1,0,"), raw.replace(b"1,1,", b"2,2,")):
            with self.subTest(data=bad), self.assertRaises(ValueError):
                skyline.assemble(bad, 2)

    def test_rejected_pivot_and_recovered_increment(self):
        result = skyline.recover()
        reject = result["unfused_unpivoted_first_rejection"]
        self.assertEqual(reject["index"], 131)
        self.assertLess(abs(reject["pivot"]), skyline.EPSILON)
        self.assertGreater(result["dense_row_interchanges"], 0)
        self.assertLess(result["dense_inf_residual_over_rhs"], 1e-10)
        self.assertLess(result["banded_inf_residual_over_rhs"], 1e-10)
        self.assertLess(result["banded_vs_dense_relative_inf"], 1e-10)
        self.assertAlmostEqual(result["increment_max"], .04611299777959, places=10)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"bad.csv"
            path.write_bytes(skyline.DEFAULT.read_bytes().replace(b"0,0,", b"0,1,", 1))
            with self.assertRaisesRegex(ValueError, "wrong matrix"):
                skyline.recover(path)
