"""Timing, harmonic and time-origin controls. Exercises the actual inference code."""
from importlib.util import find_spec
import math
import tempfile
import unittest
from pathlib import Path

READY = find_spec("numpy") is not None and find_spec("scipy") is not None
if READY:
    import numpy as np
    from hh.pulse.physics import protocol
    from tools.r3 import common
    from tools.r3.metrics import harmonic, peak, published_errors, relative, tone
    from tools.r3.origins import select
    from tools.r3.timing import Observation, information, unpack, forecast_record


@unittest.skipUnless(READY, "NumPy and SciPy required")
class Observations(unittest.TestCase):
    def setUp(self):
        self.cfg = protocol()

    def test_exact_perturbation_only_on_flow(self):
        for model in ("0D", "1D"):
            obs = Observation(self.cfg, model, 240, 4, 5)
            saved = obs.truth.copy()
            for delay in (0, 5, -3.125):
                measured = obs.observe(delay)
                np.testing.assert_array_equal(measured[:, :, 0], saved[:, :, 0])
                np.testing.assert_array_equal(saved, obs.truth)
                for j in range(3):
                    for k in (1, 2):
                        ratio = tone(measured[:, j, 1], k)/tone(saved[:, j, 1], k)
                        self.assertAlmostEqual(ratio, np.exp(-2j*np.pi*k*delay/1000), places=12)
                measured[0] = 0.
                np.testing.assert_array_equal(saved, obs.truth)

    def test_analytic_jacobian_including_delay(self):
        for model in ("0D", "1D"):
            obs = Observation(self.cfg, model, 60, 4, 5)
            v = obs.v+np.array([.21, -.05, -.1, .17])
            _, j = obs.prediction(v)
            eps = 1e-5
            finite = np.array([(obs.prediction(v+h)[0]-obs.prediction(v-h)[0])/(2*eps)
                               for h in eps*np.eye(4)]).T
            np.testing.assert_allclose(j, finite, rtol=3e-8, atol=2e-10)

    def test_rank_deficient_same_record_bad_forecast(self):
        for model in ("0D", "1D"):
            obs = Observation(self.cfg, model, 240, 0, 5)
            signal = obs.reduce(obs.observe(5)[:, 0, 1])
            sync = obs.recover(signal, 0.)
            for v in (sync, obs.v, obs.recover(signal, -5.)):
                y, jac = obs.prediction(v)
                np.testing.assert_allclose(y, signal, atol=1e-12, rtol=0.)
                info = information(jac/obs.sd[:, None], self.cfg["clock"])
                self.assertEqual(info["rank"], 3)
                self.assertIsNone(info["delay_sd_ms"])
                np.testing.assert_allclose(jac@np.array(info["null_rows"]).T, 0., atol=1e-12)
            with self.assertRaisesRegex(ValueError, "underdetermined"):
                obs.optimize(signal)
            self.assertGreater(forecast_record(obs, sync), .1)
            if model == "0D":
                self.assertAlmostEqual((unpack(sync)[2]/.12-1)*100, 12.05, delta=.02)

    def test_full_rank_does_not_mean_precise(self):
        for model in ("0D", "1D"):
            for amp in (.25, 4):
                obs = Observation(self.cfg, model, 240, amp, 5)
                y = obs.reduce(obs.observe(5)[:, 0, 1])
                pred, j = obs.prediction(obs.v)
                np.testing.assert_allclose(pred, y, atol=5e-14)
                info = information(j/obs.sd[:, None], self.cfg["clock"])
                self.assertEqual(info["rank"], 4)
                self.assertEqual(info["useful_delay_precision"], amp == 4)
                v, status, score = obs.optimize(y)
                self.assertEqual(status, "converged")
                np.testing.assert_allclose(v, obs.v, rtol=0., atol=2e-10)
                self.assertLess(score, 1e-18)

    def test_different_pressure_clocks_and_wrap(self):
        cfg = self.cfg
        cfg["common_clock"]["repeat"] = 8
        with tempfile.TemporaryDirectory() as tmp:
            report = common.study(cfg, Path(tmp))
        for row in report["trials"]:
            self.assertEqual((row["single"]["rank"], row["double"]["rank"]), (1, 2))
            self.assertLess(row["common_shift_family_max_far_error"], 1e-14)
            self.assertAlmostEqual(row["velocity_m_s"], cfg["common_clock"]["speed_m_s"])
            self.assertAlmostEqual(row["inferred_delta_ms"], cfg["common_clock"]["delta_ms"])
            self.assertNotAlmostEqual(row["velocity_m_s"], row["two_with_independent_plus_5ms_far_m_s"])
            self.assertAlmostEqual(row["cross_spectrum"][-1]["signed_apparent_ms"], -10/3, places=5)

    def test_reference_metrics_by_hand(self):
        ref = np.repeat([[1., 2., 4.]], 4, axis=0).T
        est = np.repeat([[1.5, 2., 3.]], 4, axis=0).T
        result = published_errors(est, ref, count=3)
        self.assertAlmostEqual(result["p"]["RMS"], 100*math.sqrt((.25+.0625)/3))
        self.assertAlmostEqual(result["q"]["DIAS"], 12.5)
        self.assertAlmostEqual(result["p"]["DIAS"], 50)
        self.assertAlmostEqual(result["dr"]["SYS"], -25)
        self.assertAlmostEqual(result["dp"]["MAX"], 25)
        with self.assertRaises(ValueError):
            published_errors(est, ref)
        with self.assertRaises(ValueError):
            published_errors(est, -ref, count=3)

    def test_weak_signals_are_not_normalized(self):
        self.assertIsNone(relative(np.arange(4), np.full(4, 7.))["rms_ac_relative"])
        self.assertIsNone(harmonic(1, 1e-13, 1)["lag_ms"])
        self.assertAlmostEqual(harmonic(1j, 1., 2)["lag_ms"], -125.)
        with self.assertRaises(ValueError):
            tone(np.zeros(8), 4)
        x = np.arange(10)*.01
        t, y = peak(x, 5.-100*(x-.032)**2)
        self.assertAlmostEqual(t, .032)
        self.assertAlmostEqual(y, 5.)

    def test_archived_start_row_vs_timestamp(self):
        values = np.column_stack((np.arange(1, 11)/1000, np.arange(10)))
        points, a, b = select(values, 4, 4, 1, False)
        self.assertEqual((a, b), (5, 8))
        self.assertEqual(points[:, 0].tolist(), [4, 5, 6, 7])
        self.assertEqual(select(values, 4, 4, 1, True)[1:], (6, 9))
        self.assertEqual(select(values, 4, 8, 1, False)[1:], (5, 8))
        with self.assertRaises(ValueError):
            select(values, 4, 0, 0, False)
