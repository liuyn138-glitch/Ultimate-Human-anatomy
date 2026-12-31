"""Pressure phase alone can reconstruct apparently changing beats. Purely synthetic."""
import importlib.util
import unittest

from hh.r5a import CHANNELS, Unavailable, strict_load
from tools.r5a.exchange import export, read_csv

HAVE = all(importlib.util.find_spec(p) for p in ("numpy", "scipy"))
if HAVE:
    import numpy as np
    from tools.r5a import phase


@unittest.skipUnless(HAVE, "R5A phase control needs NumPy and SciPy")
class PhaseControl(unittest.TestCase):
    def test_exact_finite_projection_even_for_arbitrary_targets(self):
        p, q = phase.generate("clock_only", .30, 234)
        rng = np.random.default_rng(1234)
        y = q[CHANNELS[0]].copy()
        y[:, 1:] = rng.standard_normal((len(p), phase.N)) + 1j*rng.standard_normal((len(p), phase.N))
        pred = phase.reference(p[:100], y[:100], p[100:])
        for k in range(1, phase.N+1):
            x = p[:100, k]
            gain = np.vdot(x, y[:100, k])/np.vdot(x, x)
            np.testing.assert_allclose(pred[:, k], p[100:, k]*gain, rtol=1.e-12, atol=1.e-13)

    def test_phase_only_does_not_use_test_amplitude_or_higher_harmonics(self):
        p, q = phase.generate("input_change", .1, 671)
        y = q[CHANNELS[1]][:100]
        expect = phase.reference(p[:100], y, p[100:])
        p[100:, 1] *= np.linspace(.5, 5., 100)
        p[100:, 2:] = 0.
        np.testing.assert_allclose(expect, phase.reference(p[:100], y, p[100:]), atol=1.e-13)
        p[-1, 1] = 0.
        with self.assertRaisesRegex(Unavailable, "phase"):
            phase.reference(p[:100], y, p[100:])

    def test_noiseless_ties_and_degenerate_alignment(self):
        for name in phase.DESIGN["amplitude"]:
            row = phase.trial(name, 0., 188)
            self.assertEqual(row["status"], "OK")
            self.assertTrue(row["analytic_tie"])
            self.assertFalse(row["strict_excluding_tie"])
            self.assertFalse(row["joint"])
            self.assertLess(abs(row["direction"]["D"]), 1.e-13)
            self.assertLess(row["scores"]["RCR"]["E"], 1.e-13)
            centred = row["scores"]["RCR"]["aligned_S_c"]
            if name == "clock_only":
                self.assertIsNone(centred)
                self.assertLess(row["scores"]["phase_reference"]["E"], 1.e-13)
            else:
                self.assertAlmostEqual(centred, 1.)
                self.assertGreater(row["scores"]["phase_reference"]["E"], 0.)

    def test_covariance_under_per_beat_origin_changes(self):
        p, q = phase.generate("input_change", .10, 345)
        y = q[CHANNELS[0]]
        before = phase.reference(p[:100], y[:100], p[100:])
        shifts = np.random.default_rng(237).uniform(-3.14, 3.14, (200, 1))
        transform = np.exp(1j*shifts*np.arange(phase.N+1))
        x, y = p*transform, y*transform
        after = phase.reference(x[:100], y[:100], x[100:])
        np.testing.assert_allclose(before*transform[100:], after, rtol=1.e-12, atol=1.e-13)

    def test_joint_output_coverage_and_undefined_exchange(self):
        self.assertEqual(len(set(phase.jobs())), 64)
        example = phase.trial("clock_only", 0., 1492)
        for ch in CHANNELS:
            self.assertTrue(all(example["leakage"][ch].values()))
            self.assertEqual(len(example["channels"][ch]["fit"]["starts"]), 12)
        js, csv = export(phase.long_rows([example]))
        decoded = strict_load(js)
        self.assertEqual(decoded, read_csv(csv))
        rows = [r for r in decoded if r["metric"] == "aligned_S_c"]
        self.assertTrue(rows and all(r["value"] is None and r["reason"] for r in rows))
        with self.assertRaises(Unavailable):
            phase.summary([example])
