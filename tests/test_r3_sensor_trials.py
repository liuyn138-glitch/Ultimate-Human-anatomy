"""Paired sensor experiments and the distinction between an extra lag and another spatial sample."""
from importlib.util import find_spec
import copy
import unittest
from unittest.mock import patch

if find_spec("numpy") and find_spec("scipy"):
    import numpy as np
    from tools.r3 import sensor_trials as trial, sensor_audit


@unittest.skipUnless(find_spec("numpy") and find_spec("scipy"), "requires NumPy and SciPy")
class Sensors(unittest.TestCase):
    def setUp(self):
        self.cfg, self.plan = trial.read(trial.CONFIG), trial.read(trial.PLAN)

    def model(self, **args):
        param = dict(hz=240, second_mmHg=4, layout="inlet_terminal", unknown_speed=True)
        design = trial.Design(**(param | args))
        return trial.Experiment(self.cfg, self.plan, design)

    def test_rank_and_derivatives_depend_on_placement(self):
        self.assertEqual(len(trial.designs(self.cfg, self.plan)), 46)
        for name, rank in (("inlet", 3), ("duplicate_inlet", 3), ("inlet_terminal", 5)):
            ex = self.model(layout=name, second_mmHg=0)
            entry = ex.check(self.cfg, None)
            self.assertEqual(entry["rank"], rank)
            self.assertEqual(entry["matched"], True)
            self.assertEqual(entry["local_sd_ms"] is None, rank < 5)
        with self.assertRaisesRegex(ValueError, "original rank"):
            ex.check(self.cfg, {"rank": 3, "n": 5})
        with self.assertRaisesRegex(ValueError, "original SD"):
            ex.check(self.cfg, {"rank": 5, "n": 5, "delay_sd_ms": 1e4})
        with self.assertRaisesRegex(ValueError, "lag columns"):
            self.model(separate=True, layout="inlet")

    def test_two_lags_only_shift_observations(self):
        base, offset, free = self.model(), self.model(extra_ms=1), self.model(extra_ms=1, separate=True)
        self.assertEqual(len({e.physical_hash for e in (base, offset, free)}), 1)
        self.assertTrue(np.array_equal(offset.clean, free.clean))
        self.assertTrue(np.array_equal(base.clean[::2], free.clean[::2]))
        self.assertGreater(np.max(abs(base.clean[1::2]-free.clean[1::2])), 0.)
        self.assertEqual(free.check(self.cfg, None)["rank"], 6)
        self.assertFalse(offset.check(self.cfg, None)["matched"])
        fit = trial.estimate(free, free.clean)
        self.assertTrue(fit["ok"])
        self.assertLess(fit["holdout_relative"], 1e-9)
        np.testing.assert_allclose(fit["values"], free.truth, rtol=1e-8, atol=1e-8)
        self.assertGreater(trial.estimate(offset, offset.clean)["cost"], 0.)

    def test_holdout_and_projection(self):
        baseline = self.model()
        self.cfg = copy.deepcopy(self.cfg)
        self.cfg["renal"]["pressure_drive_mmHg"][-1][1] *= 3
        other = self.model()
        self.assertTrue(np.array_equal(baseline.clean, other.clean))
        np.testing.assert_allclose(other.forecast, baseline.forecast*3)
        first = trial.estimate(baseline, baseline.clean)
        second = trial.estimate(other, other.clean)
        self.assertEqual(first["values"], second["values"])
        noise = trial.noise_batches(self.cfg, self.plan)[240][:4]
        same = trial.noise_batches(self.cfg, self.plan)[240][:4]
        self.assertTrue(np.array_equal(noise, same))
        analysis = baseline.observations(noise)/baseline.weight
        w = 2*np.pi*np.arange(240)/240
        selected = analysis-baseline.clean/baseline.weight
        expected = np.column_stack([noise.mean(axis=2), *[2*noise @ f(w*k)/240
                                                         for k in (1, 2) for f in (np.sin, np.cos)]])
        np.testing.assert_allclose(selected, expected, rtol=0, atol=2e-14)
        noise7 = np.sin(7*w)
        np.testing.assert_allclose(baseline.observations(noise+noise7), baseline.observations(noise),
                                   rtol=0, atol=3e-13)

    def test_scattering_replay_detects_changed_cost_and_unrecorded_clock(self):
        ex = self.model(extra_ms=-1, separate=True)
        design = trial.asdict(ex.design) | {"truth": ex.truth.tolist()}
        noise = trial.noise_batches(self.cfg, self.plan)[240][:3]
        fits = [trial.estimate(ex, y) for y in ex.observations(noise)]
        n, cost, held = sensor_audit.verify_fit(fits, noise, design, self.cfg, self.plan)
        self.assertEqual(n, 3)
        self.assertLess(cost, 1e-8)
        self.assertLess(held, 1e-10)
        for key in ("cost", "holdout_relative"):
            fake = [fits[0] | {key: fits[0][key]+1e-4}, *fits[1:]]
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "cost or held-out"):
                sensor_audit.verify_fit(fake, noise, design, self.cfg, self.plan)
        with self.assertRaisesRegex(ValueError, "shared delay"):
            sensor_audit.verify_fit(fits, noise, design | {"separate": False}, self.cfg, self.plan)
        with self.assertRaisesRegex(ValueError, "cost or held-out"):
            sensor_audit.verify_fit(fits, noise[:, ::-1], design, self.cfg, self.plan)

    def test_errors_and_boundary_retained(self):
        ex = self.model()
        with patch.object(trial, "least_squares", side_effect=ValueError("test fault")):
            broken = trial.estimate(ex, ex.clean)
        self.assertFalse(broken["ok"])
        ok = trial.estimate(ex, ex.clean)
        at_limit = dict(ok, edges=[3])
        record = trial.summarize([broken, ok, at_limit], ex)
        self.assertEqual((record["trials"], record["successful"]), (3, 2))
        self.assertEqual(record["failures"], [0])
        self.assertEqual(record["edge"], [2])
        self.assertEqual(record["edge_count"]["lag1_ms"], 1)
        self.assertEqual(record["total_starts"], 9)
        self.assertEqual(record["successful_starts"], 6)
        self.assertEqual(trial.summarize([broken], ex)["successful"], 0)
