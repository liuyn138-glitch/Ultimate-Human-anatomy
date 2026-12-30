"""Unit tests for the analytical and discrete references (no hh/ access)."""

from __future__ import annotations

import cmath
import math
import random
import unittest

import analytical_reference as ana
import discrete_reference as disc
from spec import CASES, DRIVE, STATED_MEAN_FLOW, STEPS, Bed, Drive, ParameterError

SYM = CASES["symmetric"]["L"]
LEFT = CASES["left_rp_x2"]["L"]


def rk4_periodic_x0(bed: Bed, drive: Drive, steps: int = 4000) -> float:
    """Shooting solution of the ODE itself; shares no closed form with the code."""
    def rate(t: float, x: float) -> float:
        return ((drive.dp(t) - x) / bed.rp - x / bed.rd) / bed.c

    def cycle(x: float) -> float:
        h = drive.period / steps
        for k in range(steps):
            t = k * h
            k1 = rate(t, x)
            k2 = rate(t + h / 2, x + h * k1 / 2)
            k3 = rate(t + h / 2, x + h * k2 / 2)
            k4 = rate(t + h, x + h * k3)
            x += h * (k1 + 2 * k2 + 2 * k3 + k4) / 6
        return x

    offset, slope = cycle(0.0), cycle(1.0) - cycle(0.0)
    return offset / (1.0 - slope)


class SteadyState(unittest.TestCase):
    def test_kirchhoff_current_and_voltage_laws(self):
        for bed in (SYM, LEFT, Bed(0.3, 11.0, 4.0)):
            x, q = ana.steady_x(bed, 90.0), ana.steady_flow(bed, 90.0)
            self.assertAlmostEqual((90.0 - x) / bed.rp, q, places=12)
            self.assertAlmostEqual(x / bed.rd, q, places=12)

    def test_contract_mean_flows_follow_from_parameters(self):
        for (case, side), stated in STATED_MEAN_FLOW.items():
            self.assertAlmostEqual(ana.steady_flow(CASES[case][side], DRIVE.mean), stated, places=13)

    def test_parallel_equivalence(self):
        for beds in CASES.values():
            flows = ana.steady_fixed_pressure(beds, 90.0)
            self.assertAlmostEqual(sum(flows.values()), 90.0 / ana.parallel_resistance(beds), places=12)

    def test_fixed_pressure_decouples_and_fixed_flow_couples(self):
        before, after = CASES["symmetric"], CASES["left_rp_x2"]
        a = ana.steady_fixed_pressure(before, 90.0)
        b = ana.steady_fixed_pressure(after, 90.0)
        self.assertEqual(a["R"], b["R"])
        dp, flows = ana.steady_fixed_total_flow(after, 18.0)
        self.assertAlmostEqual(sum(flows.values()), 18.0, places=12)
        self.assertGreater(flows["R"], 9.0)
        self.assertLess(flows["L"], 9.0)
        self.assertAlmostEqual(flows["L"], 18.0 * 10 / 22, places=12)
        self.assertAlmostEqual(dp, 18.0 * 120 / 22, places=12)

    def test_model_document_relative_example(self):
        """docs/MODEL.md section 1: R = (2, 1) gives (1/2, 1) and (2/3, 4/3)."""
        beds = {"L": Bed(1.0, 1.0, 1.0), "R": Bed(0.5, 0.5, 1.0)}
        self.assertEqual(ana.steady_fixed_pressure(beds, 1.0), {"L": 0.5, "R": 1.0})
        _, flows = ana.steady_fixed_total_flow(beds, 2.0)
        self.assertAlmostEqual(flows["L"], 2 / 3, places=14)
        self.assertAlmostEqual(flows["R"], 4 / 3, places=14)

    def test_left_right_exchange(self):
        beds = CASES["left_rp_x2"]
        swapped = {"L": beds["R"], "R": beds["L"]}
        for solve in (lambda b: ana.steady_fixed_pressure(b, 90.0),
                      lambda b: ana.steady_fixed_total_flow(b, 18.0)[1]):
            original, mirrored = solve(beds), solve(swapped)
            self.assertEqual(original["L"], mirrored["R"])
            self.assertEqual(original["R"], mirrored["L"])

    def test_sensitivities_match_central_differences(self):
        step = 1e-5
        base = {"rp": 4.0, "rd": 8.0, "c": 0.12}
        exact = ana.steady_sensitivities(Bed(**base), 90.0)
        for name in base:
            up, down = dict(base), dict(base)
            up[name] += step
            down[name] -= step
            for label, solve in (("dq", ana.steady_flow), ("dx", ana.steady_x)):
                slope = (solve(Bed(**up), 90.0) - solve(Bed(**down), 90.0)) / (2 * step)
                self.assertAlmostEqual(slope, exact[f"{label}_d{name}"], places=7)

    def test_limits(self):
        self.assertAlmostEqual(ana.steady_x(Bed(1e-12, 8, 0.12), 90.0), 90.0, places=9)
        self.assertAlmostEqual(ana.steady_flow(Bed(2, 1e12, 0.12), 90.0), 0.0, places=9)
        self.assertAlmostEqual(ana.steady_x(Bed(2, 1e12, 0.12), 90.0), 90.0, places=9)


class ContinuousDynamics(unittest.TestCase):
    def test_time_constants(self):
        self.assertAlmostEqual(SYM.tau, 0.192, places=15)
        self.assertAlmostEqual(LEFT.tau, 0.32, places=15)

    def test_solution_satisfies_ode(self):
        eps = 1e-5
        for bed in (SYM, LEFT):
            for i in range(37):
                t = i / 37 + 0.01
                slope = (ana.periodic_state(bed, DRIVE, t + eps).x
                         - ana.periodic_state(bed, DRIVE, t - eps).x) / (2 * eps)
                s = ana.periodic_state(bed, DRIVE, t)
                self.assertAlmostEqual(bed.c * slope, s.qin - s.qout, places=6)
                self.assertAlmostEqual(s.storage, s.qin - s.qout, places=11)
                self.assertAlmostEqual(s.qin, (DRIVE.dp(t) - s.x) / bed.rp, places=11)
                self.assertAlmostEqual(s.qout, s.x / bed.rd, places=11)

    def test_three_routes_to_periodic_initial_value(self):
        for bed in (SYM, LEFT, Bed(0.5, 20.0, 0.02), Bed(3.0, 5.0, 2.0)):
            closed = ana.periodic_state(bed, DRIVE, 0.0).x
            self.assertAlmostEqual(closed, ana.periodic_x0_by_quadrature(bed, DRIVE), places=10)
            self.assertAlmostEqual(closed, rk4_periodic_x0(bed, DRIVE), places=8)

    def test_transient_decays_with_tau(self):
        x_star = ana.periodic_state(SYM, DRIVE, 0.0).x
        self.assertAlmostEqual(ana.initial_value_x(SYM, DRIVE, 0.0, 0.0), 0.0, places=12)
        t = 3.0
        gap = ana.initial_value_x(SYM, DRIVE, 0.0, t) - ana.periodic_state(SYM, DRIVE, t).x
        self.assertAlmostEqual(gap, -x_star * math.exp(-t / SYM.tau), places=12)

    def test_frequency_response_identities(self):
        for w in (1e-6, 0.5, 2 * math.pi, 1e3):
            h = ana.transfer_x(LEFT, w)
            direct = LEFT.rd / complex(LEFT.rp + LEFT.rd, w * LEFT.c * LEFT.rp * LEFT.rd)
            self.assertLess(abs(h - direct), 1e-15)
            self.assertLess(abs(ana.transfer_qin(LEFT, w) - (1 - h) / LEFT.rp), 1e-15)
            self.assertLess(abs(ana.transfer_qout(LEFT, w) - h / LEFT.rd), 1e-15)
        corner = 1 / LEFT.tau
        gain, phase = ana.amplitude_phase(ana.transfer_x(LEFT, corner))
        self.assertAlmostEqual(gain, (8 / 12) / math.sqrt(2), places=14)
        self.assertAlmostEqual(phase, -math.pi / 4, places=14)

    def test_high_frequency_limits(self):
        """At high frequency the compliance is a short: |qin| -> |D|/Rp and
        |qout| -> |D|/(w C Rp Rd), a first-order roll-off."""
        w = 1e9
        self.assertAlmostEqual(abs(ana.transfer_qin(SYM, w)), 1 / SYM.rp, places=9)
        roll_off = abs(ana.transfer_qout(SYM, w)) * w * SYM.c * SYM.rp * SYM.rd
        self.assertAlmostEqual(roll_off, 1.0, places=12)

    def test_inflow_leads_and_outflow_lags(self):
        w = DRIVE.omega
        for bed in (SYM, LEFT):
            self.assertGreater(cmath.phase(ana.transfer_qin(bed, w)), 0.0)
            self.assertLess(cmath.phase(ana.transfer_qout(bed, w)), 0.0)

    def test_outflow_is_invariant_under_resistance_exchange(self):
        """R and tau are symmetric in Rp <-> Rd, hence so is the outflow response.

        Outflow data alone can therefore never tell the two resistances apart;
        inflow or intermediate pressure is needed.
        """
        a, b = Bed(4.0, 8.0, 0.12), Bed(8.0, 4.0, 0.12)
        for w in (0.0, 1.0, DRIVE.omega, 50.0):
            self.assertLess(abs(ana.transfer_qout(a, w) - ana.transfer_qout(b, w)), 1e-16)
        w = DRIVE.omega
        self.assertGreater(abs(ana.transfer_qin(a, w) - ana.transfer_qin(b, w)), 0.05)
        for p, q in zip(disc.transfer_solution(a, DRIVE, 60), disc.transfer_solution(b, DRIVE, 60)):
            self.assertAlmostEqual(p.qout, q.qout, places=12)

    def test_dynamic_fixed_total_flow(self):
        beds = CASES["left_rp_x2"]
        dp, flows = ana.fixed_total_flow_phasors(beds, 3 + 1j, DRIVE.omega)
        self.assertLess(abs(sum(flows.values()) - (3 + 1j)), 1e-13)
        for side, bed in beds.items():
            self.assertLess(abs(flows[side] - ana.transfer_qin(bed, DRIVE.omega) * dp), 1e-13)


class DiscreteDynamics(unittest.TestCase):
    def test_three_discrete_routes_agree(self):
        for bed in (SYM, LEFT):
            for n in (1, 2, 3, 30, 60, STEPS):
                transfer = disc.transfer_solution(bed, DRIVE, n)
                circulant = disc.circulant_states(bed, DRIVE, n)
                exact = disc.decimal_solution(bed, DRIVE, n)
                for a, b, d in zip(transfer, circulant, exact):
                    self.assertLess(abs(a.x - float(d)), 5e-13)
                    self.assertLess(abs(b.x - float(d)), 5e-13)

    def test_backward_euler_equations_hold(self):
        for bed in (SYM, LEFT):
            for s in disc.transfer_solution(bed, DRIVE, STEPS):
                self.assertLess(abs(s.qin - s.qout - s.storage), 1e-11)

    def test_mean_is_exact_at_any_resolution(self):
        """Cyclic differences telescope, so truncation error never biases the mean."""
        for n in (4, 7, 60, 240):
            states = disc.transfer_solution(LEFT, DRIVE, n)
            self.assertAlmostEqual(math.fsum(s.qin for s in states) / n, 7.5, places=12)
            self.assertAlmostEqual(math.fsum(s.qout for s in states) / n, 7.5, places=12)

    def test_constant_drive_is_a_fixed_point(self):
        drive = Drive(amplitude=0.0)
        for solve in (disc.transfer_solution, disc.circulant_states):
            for s in solve(LEFT, drive, 48):
                self.assertAlmostEqual(s.x, 60.0, places=12)
                self.assertAlmostEqual(s.qin, 7.5, places=12)
                self.assertAlmostEqual(s.storage, 0.0, places=10)

    def test_pressure_reference_translation(self):
        """Only pressure differences matter: shifting pa and pv shifts pc alone."""
        shifted = Drive(pv=DRIVE.pv + 37.5)
        for a, b in zip(disc.transfer_solution(LEFT, DRIVE, STEPS),
                        disc.transfer_solution(LEFT, shifted, STEPS)):
            self.assertAlmostEqual(b.pc - a.pc, 37.5, places=11)
            self.assertEqual((a.qin, a.qout, a.storage), (b.qin, b.qout, b.storage))

    def test_linearity_with_arbitrary_periodic_drive(self):
        rng = random.Random(20260101)
        n = 90
        d1 = [rng.uniform(50, 130) for _ in range(n)]
        d2 = [rng.uniform(-20, 20) for _ in range(n)]
        x1 = disc.circulant_solution(SYM, d1, 1.0)
        x2 = disc.circulant_solution(SYM, d2, 1.0)
        x3 = disc.circulant_solution(SYM, [2 * a - 3 * b for a, b in zip(d1, d2)], 1.0)
        for a, b, c in zip(x1, x2, x3):
            self.assertAlmostEqual(2 * a - 3 * b, c, places=10)
        mu = (1.0 / n) / SYM.tau
        for k in range(n):
            residual = (1 + mu) * x1[k] - x1[k - 1] - (1.0 / n) * d1[k] / (SYM.c * SYM.rp)
            self.assertLess(abs(residual), 1e-12)

    def test_unconditional_stability(self):
        for ratio in (1e-9, 1e-3, 1.0, 2.0, 10.0, 1e9):
            a = disc.amplification_factor(SYM, ratio * SYM.tau)
            self.assertGreater(a, 0.0)
            self.assertLess(a, 1.0)

    def test_truncation_error_closed_form(self):
        for bed in (SYM, LEFT):
            for n in (60, 240, 960):
                phasor = disc.truncation_phasor(bed, DRIVE, n)
                measured = disc.max_error(disc.transfer_solution(bed, DRIVE, n),
                                          disc.continuous_samples(bed, DRIVE, n), "pc")
                self.assertLessEqual(measured, abs(phasor) + 1e-12)
                self.assertGreater(measured, 0.998 * abs(phasor))
                leading = disc.leading_truncation_amplitude(bed, DRIVE, n)
                self.assertLess(abs(abs(phasor) / leading - 1), 6.0 / n)


class ExtremeAndInvalid(unittest.TestCase):
    def test_extreme_valid_regimes_against_decimal(self):
        """tau/T from about 1e-7 to 1e8; relative error stays near round-off."""
        beds = [Bed(2, 8, 6e-8), Bed(2, 8, 1e-3), Bed(1e-6, 8, 0.12), Bed(1e6, 8, 0.12),
                Bed(2, 1e9, 0.12), Bed(2, 1e-9, 0.12), Bed(2, 8, 1e4), Bed(2, 8, 6e7)]
        for bed in beds:
            exact = [float(v) for v in disc.decimal_solution(bed, DRIVE, 60)]
            for states in (disc.transfer_solution(bed, DRIVE, 60), disc.circulant_states(bed, DRIVE, 60)):
                for s, reference in zip(states, exact):
                    self.assertLess(abs(s.x - reference), 2e-13 * max(1.0, abs(reference)), bed)

    def test_invalid_parameters_are_rejected(self):
        good = dict(rp=2.0, rd=8.0, c=0.12)
        for name in good:
            for bad in (0.0, -1.0, math.nan, math.inf, -math.inf, "2", None, True):
                with self.subTest(name=name, bad=bad), self.assertRaises(ParameterError):
                    Bed(**{**good, name: bad})
        for bad in (0.0, -1.0, math.nan, math.inf):
            with self.assertRaises(ParameterError):
                Drive(period=bad)
        for bad in (0, -3, 2.5, True, None):
            with self.assertRaises(ParameterError):
                disc.transfer_solution(SYM, DRIVE, bad)
        with self.assertRaises(ParameterError):
            ana.parallel_resistance({})


if __name__ == "__main__":
    unittest.main()
