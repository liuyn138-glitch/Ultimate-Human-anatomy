"""Tests for the R1 regulated branch."""

from __future__ import annotations

import math
import random
import unittest
from dataclasses import replace

import regulation as reg
import regulation_study as study
from spec import CASES, DRIVE, Bed, ParameterError

SYM, LEFT = CASES["symmetric"]["L"], CASES["left_rp_x2"]["L"]
REST = (72.0, 0.0, 0.0)


def flat(_: float) -> float:
    return 90.0


class Parameters(unittest.TestCase):
    def test_invalid_values_are_rejected(self):
        for name, bad in (("limit_m", 0), ("limit_w", -1), ("tau_w", 0), ("tau_m", -1), ("delay", -1), ("gain_w", -0.1),
                          ("x_ref", 0), ("q_ref", math.nan), ("gain_m", math.inf), ("tau_w", None), ("delay", True)):
            with self.subTest(name=name), self.assertRaises(ParameterError):
                replace(reg.DEFAULT, **{name: bad})

    def test_invalid_integration_settings(self):
        for settings in ({"h": 0.0}, {"h": 0.1, "theta": 0.4}, {"h": 0.1, "theta": 1.1}, {"h": 20.0}):
            with self.subTest(settings=settings), self.assertRaises(ParameterError):
                reg.simulate(SYM, reg.DEFAULT, flat, steps=5, initial=REST, **settings)

    def test_step_counts_must_be_positive_integers(self):
        """A negative count used to return the initial state as if it were a run."""
        for steps in (-2, 0, 1.0, True, None):
            for solver in (reg.simulate, reg.rk4):
                with self.subTest(steps=steps, solver=solver.__name__), self.assertRaises(ParameterError):
                    solver(SYM, reg.DEFAULT, flat, 0.1, steps, REST)


class Steady(unittest.TestCase):
    def test_baseline_is_fixed_for_every_gain(self):
        for gm in (-0.5, 0.0, 0.7, 1.0):
            for gw in (0.0, 1.5, 5.0):
                x, q = reg.steady(SYM, replace(reg.DEFAULT, gain_m=gm, gain_w=gw), 90)
                self.assertAlmostEqual(x, 72, places=10)
                self.assertAlmostEqual(q, 9, places=10)

    def test_cheap_experiments_pass(self):
        for run in (study.degeneracy, study.closed_forms, study.proximal_doubling, study.prescribed_total, study.curves):
            with self.subTest(run=run.__name__):
                self.assertEqual(run()["status"], "PASS")

    def test_lambert_w(self):
        for z in (0.0, 1e-9, 0.3, 1.0, 50.0, 1e9):
            w = reg.lambert_w(z)
            self.assertAlmostEqual(w * math.exp(w), z, delta=1e-14 * (1 + z))

    def test_wrong_feedback_sign_is_visible(self):
        """Passive distension, the opposite sign, must worsen the loss of flow."""
        fall = 1 - reg.steady(LEFT, replace(reg.DEFAULT, gain_m=-0.5, gain_w=0.0), 90)[1] / 9
        self.assertGreater(fall, 1 / 6 + 0.01)

    def test_local_formula_does_not_guarantee_uniqueness(self):
        wide = replace(reg.DEFAULT, gain_m=4.0, limit_m=3.0, gain_w=0.0)
        self.assertLess(wide.gain_m, reg.local_fold_gain(SYM, wide))
        self.assertFalse(reg.is_monotone(SYM, wide))
        self.assertEqual(len(reg.steady_states(SYM, wide, 90)), 3)
        with self.assertRaises(ParameterError):
            reg.steady(SYM, wide, 90)
        self.assertTrue(reg.is_monotone(SYM, replace(wide, gain_m=3.7)))

    def test_states_below_the_former_scan_are_found(self):
        """Reported by the producer: Rp = 40000 gave no state although x = 0.018 mmHg."""
        for rp, rd, dp in ((4e4, 8.0, 90.0), (1e9, 1e-3, 90.0), (1e-9, 1e3, 90.0), (2.0, 8.0, 1e-6), (2.0, 8.0, 1e6)):
            with self.subTest(rp=rp, rd=rd, dp=dp):
                x, q = reg.steady(Bed(rp, rd, 0.12), reg.OFF, dp)
                self.assertAlmostEqual(x / (dp * rd / (rp + rd)), 1, delta=1e-12)
                self.assertAlmostEqual(q / (dp / (rp + rd)), 1, delta=1e-12)

    def test_range_contains_every_state(self):
        rng = random.Random(2)
        for _ in range(150):
            r = replace(reg.DEFAULT, gain_m=rng.uniform(-3, 6), limit_m=rng.uniform(0.1, 4), gain_w=rng.uniform(0, 5), limit_w=rng.uniform(0.1, 2))
            bed, dp = Bed(10 ** rng.uniform(-3, 5), 10 ** rng.uniform(-2, 3), 0.12), 10 ** rng.uniform(0, 3)
            low, high = reg.steady_range(bed, r, dp)
            states = reg.steady_states(bed, r, dp, 300)
            self.assertEqual(len(states) % 2, 1, (bed, r, dp))
            for x, q in states:
                self.assertTrue(low * (1 - 1e-9) <= x <= high * (1 + 1e-9), (bed, r, dp))
                self.assertAlmostEqual((x + bed.rp * q) / dp, 1, delta=1e-9)

    def test_pair_and_tangent_at_a_fold(self):
        """Two states closer than the scan step, then exactly one, then none."""
        wide = replace(reg.DEFAULT, gain_m=4.0, limit_m=3.0, gain_w=0.0)
        top = reg._extremum(lambda x: -reg.drive_of(SYM, wide, x), 40.0, 80.0)
        turn = reg.drive_of(SYM, wide, top)
        for shift, count in ((-1e-9, 3), (0.0, 2), (1e-9, 1)):
            with self.subTest(shift=shift):
                self.assertEqual(len(reg.steady_states(SYM, wide, turn * (1 + shift))), count)


class Dynamics(unittest.TestCase):
    def difference(self, r: reg.Regulation, h: float, theta: float = 0.5, seconds: int = 6) -> float:
        n = round(1 / h)
        own = reg.simulate(LEFT, r, DRIVE.dp, h, seconds * n, REST, theta).qout
        other = [q for _, q in reg.rk4(LEFT, r, DRIVE.dp, h / 4, seconds * n * 4, REST)][::4]
        return max(abs(a - b) for a, b in zip(own, other))

    def test_feedback_without_delay_is_second_order(self):
        r = replace(reg.DEFAULT, delay=0.0, tau_w=1.0, tau_m=0.5)
        coarse, fine = self.difference(r, 1 / 60), self.difference(r, 1 / 120)
        self.assertAlmostEqual(math.log2(coarse / fine), 2.0, delta=0.03)

    def test_delay_between_samples_is_second_order(self):
        r = replace(reg.DEFAULT, delay=0.7071, tau_w=1.0, tau_m=0.5)
        self.assertLess(self.difference(r, 1 / 240), 3e-4)
        self.assertLess(self.difference(r, 1 / 240), self.difference(r, 1 / 120) / 3)

    def test_instant_pressure_dependence_is_the_limit_of_a_fast_response(self):
        instant = reg.simulate(LEFT, replace(reg.DEFAULT, tau_m=0.0, gain_w=0.0), DRIVE.dp, 1 / 240, 480, REST).qout
        fast = reg.simulate(LEFT, replace(reg.DEFAULT, tau_m=1e-7, gain_w=0.0), DRIVE.dp, 1 / 240, 480, REST).qout
        self.assertLess(max(abs(a - b) for a, b in zip(instant[1:], fast[1:])), 1e-6)

    def test_mass_balance_of_the_contract_scheme(self):
        t = reg.simulate(LEFT, reg.DEFAULT, DRIVE.dp, 1 / 240, 2400, REST)
        worst = max(abs(t.qin[k] - t.qout[k] - LEFT.c * 240 * (t.x[k] - t.x[k - 1])) for k in range(1, len(t.x)))
        self.assertLess(worst, 1e-9)

    def test_feedback_cannot_act_before_its_delay(self):
        both = reg.simulate(LEFT, reg.DEFAULT, flat, 0.05, 220, REST).qout
        single = reg.simulate(LEFT, study.MYOGENIC, flat, 0.05, 220, REST).qout
        self.assertLess(max(abs(a - b) for a, b in zip(both[:201], single[:201])), 1e-12)
        self.assertGreater(abs(both[220] - single[220]), 1e-3)


class Stability(unittest.TestCase):
    def test_hopf_point_is_a_root(self):
        gain, omega = reg.hopf_point(SYM, reg.DEFAULT)
        chi = reg.characteristic(SYM, replace(reg.DEFAULT, gain_w=gain), 72.0, 9.0)
        self.assertLess(abs(chi(complex(0, omega))), 1e-9)
        for factor, count in ((0.999, 0), (1.001, 2)):
            self.assertEqual(reg.unstable_roots(SYM, replace(reg.DEFAULT, gain_w=gain * factor), 72.0, 9.0), count)

    def test_no_instability_without_delay(self):
        for gw in (1.0, 10.0, 100.0):
            self.assertEqual(reg.unstable_roots(SYM, replace(reg.DEFAULT, delay=0.0, gain_w=gw), 72.0, 9.0), 0)

    def test_long_delays_are_counted_correctly(self):
        """Once unstable, a longer delay only adds roots; checked against simulation."""
        counts = [reg.unstable_roots(SYM, replace(reg.DEFAULT, delay=d), 72.0, 9.0) for d in (10, 20, 25, 30, 40, 80, 160)]
        self.assertEqual(counts[:2], [0, 0])
        self.assertTrue(all(b >= a for a, b in zip(counts, counts[1:])), counts)
        self.assertGreaterEqual(counts[2], 2)
        r = replace(reg.DEFAULT, delay=30.0)
        q = reg.simulate(SYM, r, flat, 0.1, 12000, (72.0, 0.0, 1e-4), 0.5).qout
        self.assertGreater(max(abs(v - 9) for v in q[-1500:]), 10 * max(abs(v - 9) for v in q[600:2100]))

    def test_growth_rate_estimator(self):
        samples = [math.exp(-0.01 * k * 2) * math.cos(0.2 * k * 2 + 0.3) for k in range(60)]
        s = study.prony(samples, 2.0)
        self.assertAlmostEqual(s.real, -0.01, places=10)
        self.assertAlmostEqual(s.imag, 0.2, places=10)


if __name__ == "__main__":
    unittest.main()
