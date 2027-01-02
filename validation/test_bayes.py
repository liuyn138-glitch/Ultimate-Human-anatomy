"""Tests for the R2 estimation prototype."""

from __future__ import annotations

import math
import random
import unittest
from dataclasses import replace

import bayes
import bayes_study as study
from identifiability import equal_outflow_family
from spec import CASES, DRIVE, ParameterError

LEFT = bayes.theta_of(CASES["left_rp_x2"]["L"])


class Coordinates(unittest.TestCase):
    def test_round_trip_and_unit_volume(self):
        rng = random.Random(1)
        for _ in range(50):
            theta = [rng.uniform(-6, 6) for _ in range(3)]
            for a, b in zip(bayes.to_theta(bayes.to_phi(theta)), theta):
                self.assertAlmostEqual(a, b, places=12)
            (a, b, c), (d, e, f), (g, h, i) = bayes._slope(bayes.to_phi, theta)
            self.assertAlmostEqual(abs(a * (e * i - f * h) - b * (d * i - f * g) + c * (d * h - e * g)), 1, places=7)

    def test_equal_outflow_beds_differ_in_one_coordinate_only(self):
        base = bayes.to_phi(LEFT)
        for bed in equal_outflow_family(CASES["left_rp_x2"]["L"], (0.107, 0.2, 0.5)):
            phi = bayes.to_phi(bayes.theta_of(bed))
            self.assertAlmostEqual(phi[0], base[0], places=12)
            self.assertAlmostEqual(phi[1], base[1], places=12)
            self.assertGreater(abs(phi[2] - base[2]), 0.05)


class Data(unittest.TestCase):
    def test_partial_cycles_are_rejected(self):
        for samples, steps in (([1.0] * 250, 240), ([], 240), ([1.0] * 3, 3)):
            with self.subTest(n=len(samples)), self.assertRaises(ParameterError):
                bayes.reduce_samples("qin", samples, steps, 0.1)

    def test_unknown_signal_and_noise_model(self):
        with self.assertRaises(ParameterError):
            bayes.gains(bayes.to_phi(LEFT), "pa", bayes.rate())
        for bad in ({"noise": "guess"}, {"gain_sd": -1}, {"inflation": 0.5}):
            with self.subTest(bad=bad), self.assertRaises(ParameterError):
                bayes.Problem((), **bad)

    def test_residual_correlation_is_measured(self):
        for r in (0.0, 0.8):
            o, = bayes.synthesize(LEFT, ("qin",), random.Random(3), cycles=40, correlation=r)
            self.assertAlmostEqual(o.lag, r, delta=0.04)
            self.assertAlmostEqual(math.sqrt(o.rss / o.count), 0.1, delta=0.005)


class Inference(unittest.TestCase):
    def test_without_data_both_methods_return_the_prior(self):
        """An exact answer: normal marginals, although the density is curved in phi."""
        p = bayes.Problem(())
        sample = bayes.importance(p, 20000, random.Random(4), freedom=3, widen=1.5)
        for k, (m, s) in enumerate(zip(bayes.PRIOR.mean, bayes.PRIOR.sd)):
            grid = bayes.quadrature(p, k, "theta")
            for mean, sd, tolerance in ((*grid.moments(), 1e-6), (*sample.moments(lambda v: bayes.to_theta(v)[k]), 0.05)):
                self.assertAlmostEqual((mean - m) / s, 0, delta=tolerance)
                self.assertAlmostEqual(sd / s, 1, delta=tolerance)
            self.assertAlmostEqual(grid.below(m + 1.959964 * s), 0.975, delta=1e-3)

    def test_methods_agree_with_an_unknown_pressure_scale(self):
        p = bayes.Problem(bayes.expected(LEFT, ("qin",)), gain_sd=0.02)
        sample = bayes.importance(p, 20000, random.Random(5))
        for k in (0, 2):
            mean, sd = bayes.quadrature(p, k, "theta", fine=0.5, coarse=1.0, reach=6).moments()
            m, s = sample.moments(lambda v: bayes.to_theta(v)[k])
            self.assertAlmostEqual((m - mean) / sd, 0, delta=0.05)
            self.assertAlmostEqual(s / sd, 1, delta=0.04)
            self.assertGreater(sd, 0.0199)

    def test_estimated_noise_approaches_known_noise(self):
        known = bayes.Problem(bayes.expected(LEFT, ("qin",), 40))
        free = replace(known, noise="estimated")
        for axis in range(3):
            a, b = (bayes.quadrature(p, axis).moments() for p in (known, free))
            self.assertAlmostEqual((a[0] - b[0]) / a[1], 0, delta=0.01)
            self.assertAlmostEqual(a[1] / b[1], 1, delta=0.01)

    def test_mode_search_where_only_the_prior_acts(self):
        """These four data sets stalled while the prior's curvature was ignored."""
        for i in (396, 909, 1803, 1955):
            rng = random.Random(f"{study.SEED}/仅流出/{i}")
            truth = bayes.PRIOR.draw(rng)
            p = bayes.Problem(bayes.synthesize(truth, ("qout",), rng))
            v, _ = bayes.mode(p)
            best = p.log_density(v)
            for k in range(3):
                for d in (-1e-3, 1e-3):
                    self.assertLessEqual(p.log_density([x + d * (j == k) for j, x in enumerate(v)]), best)

    def test_resampling_keeps_the_weights(self):
        w = bayes.Weighted([(0.0,), (1.0,), (2.0,)], [0.25, 0.5, 0.25])
        self.assertEqual([v[0] for v in w.resample(8)], [0, 0, 1, 1, 1, 1, 2, 2])
        self.assertAlmostEqual(w.effective, 1 / 0.375)
        self.assertEqual(w.quantiles(lambda v: v[0], (0.1, 0.5, 0.9)), [0, 1, 2])


class Study(unittest.TestCase):
    def test_cheap_experiments_pass(self):
        for run in (study.sufficiency, study.regulated_truth, study.numerical_error, study.outflow_only):
            with self.subTest(run=run.__name__):
                self.assertEqual(run()["status"], "PASS")

    def test_calibration_reacts_to_a_wrong_noise_level(self):
        table = study.calibrate(["流入", "噪声被低估一半"], 150, 400, 1)
        good, bad = (table[k]["coverage"]["c"]["0.95"] for k in ("流入", "噪声被低估一半"))
        self.assertGreater(good, 0.88)
        self.assertLess(bad, 0.82)

    def test_chi_square_tail(self):
        self.assertAlmostEqual(study.chi_square_tail(30.1435, 19), 0.05, delta=5e-4)
        self.assertAlmostEqual(study.chi_square_tail(43.8202, 19), 0.001, delta=1e-4)


class Inputs(unittest.TestCase):
    """The five calls of reports/codex/r2/README.md and their neighbours must be refused."""

    def test_step_counts(self):
        for steps in (0, -4, 3, 4.0, True):
            with self.subTest(steps=steps), self.assertRaises(ParameterError):
                bayes.reduce_samples("qin", [7.0, 8.0, 9.0, 8.0], steps, 0.1)
            with self.subTest(steps=steps), self.assertRaises(ParameterError):
                bayes.expected((1, 2, 3), ("qin",), steps=steps)
        for cycles in (0, -1, math.nan, math.inf):
            with self.subTest(cycles=cycles), self.assertRaises(ParameterError):
                bayes.expected((1, 2, 3), ("qin",), cycles)

    def test_noise_signals_and_samples(self):
        good = [7.0, 8.0, 9.0, 8.0]
        for sigma in (-0.1, 0.0, math.nan, math.inf):
            with self.subTest(sigma=sigma), self.assertRaises(ParameterError):
                bayes.reduce_samples("qin", good, 4, sigma)
            with self.subTest(sigma=sigma), self.assertRaises(ParameterError):
                bayes.expected((1, 2, 3), ("qin",), noise={"qin": sigma})
        for signal, samples in (("pa", good), ("", good), ("qin", [7.0, math.nan, 9.0, 8.0]), ("qin", [7.0, math.inf, 9.0, 8.0]), ("qin", [])):
            with self.subTest(signal=signal, samples=samples), self.assertRaises(ParameterError):
                bayes.reduce_samples(signal, samples, 4, 0.1)

    def test_scales(self):
        for bad in (math.nan, math.inf, -1.0):
            with self.subTest(gain_sd=bad), self.assertRaises(ParameterError):
                bayes.Problem((), gain_sd=bad)
            with self.subTest(inflation=bad), self.assertRaises(ParameterError):
                bayes.Problem((), inflation=bad)
        for bad in (math.nan, math.inf, 0.0, -1.0):
            with self.subTest(prior_sd=bad), self.assertRaises(ParameterError):
                bayes.Prior(sd=(0.5, bad, 0.5))

    def test_quantile_levels(self):
        w = bayes.Weighted([(1,), (2,)], [0.4, 0.6])
        for level in (-1, -1e-9, 1 + 1e-9, math.nan):
            with self.subTest(level=level), self.assertRaises(ParameterError):
                w.quantiles(lambda r: r[0], (0.5, level))
        self.assertEqual(w.quantiles(lambda r: r[0], (0, 0.39, 0.41, 1)), [1, 1, 2, 2])

    def test_noise_cannot_be_estimated_without_a_residual(self):
        clean = bayes.reduce_samples("qin", bayes.waveform(LEFT, "qin", 240), 240, 0.1)
        self.assertLess(clean.rss, 1e-20)
        with self.assertRaises(ParameterError):
            bayes.Problem((clean,), noise="estimated")
        bayes.Problem((clean,))                                       # known noise stays valid
        noisy = bayes.synthesize(LEFT, ("qin",), random.Random(1), noise={"qin": 1e-6})
        self.assertGreater(bayes.Problem(noisy, noise="estimated").scale(noisy[0]), 0)


if __name__ == "__main__":
    unittest.main()
