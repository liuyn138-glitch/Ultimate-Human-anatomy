"""Reject corrupted observations without consulting the primary implementations."""
import csv
from importlib.util import find_spec
from pathlib import Path
import tempfile
import unittest

if find_spec("scipy") and find_spec("numpy"):
    import numpy as np
    from tools.r3 import independent as audit


@unittest.skipUnless(find_spec("scipy") and find_spec("numpy"), "requires SciPy and NumPy")
class Independent(unittest.TestCase):
    def setUp(self):
        self.cfg = audit.read(audit.CONFIG)

    def test_storage_sign_and_cancelling_fault(self):
        t = np.zeros((3, 9))
        t[:, 7] = [5., 6., 7.]
        t[:, 6] = [10., 12., 14.]
        t[:, 1] = 4.
        t[:, 8] = 2.
        r = np.array([[4., 3., 2., 4.], [4., 3., 2., 4.]])

        def compute(cap, receipt):
            return audit.balances(t, receipt, cap, 5., 1., self.cfg["solver"])

        baseline = compute(.5, r)
        self.assertEqual(baseline["rk"]["total"]["separate_prefix"], 0.)
        self.assertEqual(baseline["native_trapezoid_prefix_relative"], 0.)
        with self.assertRaisesRegex(ValueError, "conservation"):
            compute(0, r)
        with self.assertRaisesRegex(ValueError, "conservation"):
            compute(.5, r*[1., -1., 1., 1.])
        broken = r.copy()
        broken[:, 2] += [1., -1.]
        with self.assertRaisesRegex(ValueError, "conservation"):
            compute(.5, broken)

    def test_backward_travel_on_lossless_line(self):
        r = dict(self.cfg["renal"], mu_Pa_s=0.)
        c, length = r["c_d_m_s"], r["L_m"]
        zc, _, _ = audit.line(length, c, r)
        p, q = audit.backward(length, c, 7, .6*zc, .4*zc, 0., r)
        phase = np.exp(2j*np.pi*7*np.array([1., .5, 0.])*length/c)
        np.testing.assert_allclose(p/zc, phase, rtol=1e-11)
        np.testing.assert_allclose(q, phase, rtol=1e-11)

    def test_table_and_coefficient_faults(self):
        r = self.cfg["renal"]
        d = self.cfg["decision"]
        d.update(lengths_mm=[80], Rp=[4], frequencies_Hz=[1], fraction_x=[.5], delay_uncertainty_ms=[0])
        zc, _, resistance = audit.line(.08, 6., r)
        rd, cap = r["Rd"]*audit.RU, r["C"]/audit.RU
        p, q = audit.backward(.08, 6., 1., 4*audit.RU-resistance, rd, cap, r)
        rows = []
        for output, h, h0 in (("p", p[1]/q[0], 4*audit.RU+rd/(1+2j*np.pi*rd*cap)), ("q", q[1]/q[0], 1.)):
            ratio = h0/h
            phi = float(np.angle(ratio, deg=True))
            label = "0D" if abs(phi) <= 3 and abs(abs(ratio)-1) <= .03 else "1D"
            rows.append(dict(L_mm=80, rp_old=4, rp_matched=4-resistance/audit.RU, f_Hz=1, x_over_L=.5,
                             output=output, lag_bound_ms=0, absolute_gain_1D_SI=abs(h), absolute_gain_0D_SI=abs(h0),
                             gain_ratio_0D_over_1D=abs(ratio), phase_0D_minus_1D_deg=phi,
                             phase_uncertainty_deg=0, decision=label))

        def evaluate(records):
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp)/"check.csv"
                with path.open("w", newline="") as stream:
                    writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
                    writer.writeheader()
                    writer.writerows(records)
                return audit.decisions(path, self.cfg)

        self.assertEqual(evaluate(rows)["consistent"], 2)
        with self.assertRaisesRegex(ValueError, "missing"):
            evaluate(rows[:1])
        with self.assertRaisesRegex(ValueError, "duplicate"):
            evaluate(rows*2)
        for key, val in (("phase_0D_minus_1D_deg", 90), ("absolute_gain_0D_SI", 1e6),
                         ("decision", "ambiguous"), ("L_mm", 8)):
            with self.subTest(key=key), self.assertRaises(ValueError):
                evaluate([rows[0] | {key: val}, rows[1]])

    def test_additional_information(self):
        obj = audit.measure_design(self.cfg)
        self.assertLess(max(obj["columns_relative"]), 1e-6)
        rows = {(s["layout"], s["hz"], s["unknown_speed"], s["second_mmHg"]): s for s in obj["rows"]}
        self.assertEqual(len(rows), 36)
        self.assertEqual(rows["inlet", 240, True, 0]["rank"], 3)
        self.assertEqual(rows["duplicate_inlet", 240, True, 0]["rank"], 3)
        for key, row in rows.items():
            loc, hz, free, a = key
            if loc == "inlet" and row["rank"] == row["n"]:
                ref = rows["duplicate_inlet", hz, free, a]["delay_sd_ms"]
                self.assertAlmostEqual(row["delay_sd_ms"]/ref, np.sqrt(2), places=8)
