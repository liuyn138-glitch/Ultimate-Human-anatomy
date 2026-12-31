"""Tests for the identifiability prototype."""

from __future__ import annotations

import math
import random
import unittest

import identifiability as ident
from discrete_reference import transfer_solution
from spec import CASES, DRIVE

BED = CASES["left_rp_x2"]["L"]


class Identifiability(unittest.TestCase):
    def test_ranks(self):
        ranks = {name: ident.analyse(BED, signals)["rank"] for name, signals in ident.SETS.items()}
        self.assertEqual(ranks, {"平均流入": 1, "流出波形": 2, "流入波形": 3, "储血单元压力波形": 2,
                                 "流入与流出波形": 3, "流出波形与储血单元压力": 3, "流入波形与储血单元压力": 3})

    def test_mean_flow_only_sees_the_total_resistance(self):
        """The null space contains every change that keeps Rp + Rd, and all of C."""
        j = ident.jacobian(BED, ("mean_q",))[0]
        self.assertAlmostEqual(j[0] / BED.rp, j[1] / BED.rd, places=3)
        self.assertAlmostEqual(j[2], 0.0, places=6)

    def test_equal_outflow_family_is_exact_in_the_time_domain(self):
        reference = transfer_solution(BED, DRIVE, 240)
        family = ident.equal_outflow_family(BED, (0.12, 0.15, 0.5))
        self.assertEqual(len(family), 3)
        for bed in family:
            states = transfer_solution(bed, DRIVE, 240)
            self.assertLess(max(abs(a.qout - b.qout) for a, b in zip(reference, states)), 1e-12)
        inflow = max(abs(a.qin - b.qin) for a, b in zip(reference, transfer_solution(family[2], DRIVE, 240)))
        self.assertGreater(inflow, 1.0)
        self.assertEqual(ident.equal_outflow_family(BED, (0.05,)), [])

    def test_bound_matches_a_simulated_estimator(self):
        """Linearised least squares on noisy inflow reaches the predicted spread."""
        rng = random.Random(7)
        j = ident.jacobian(BED, ("qin",))
        information = [[math.fsum(r[a] * r[b] for r in j) for b in range(3)] for a in range(3)]
        values, vectors = ident.eigen(information)
        spread = [0.0, 0.0, 0.0]
        trials = 4000
        for _ in range(trials):
            noise = [rng.gauss(0, 1) for _ in j]
            score = [math.fsum(j[i][a] * noise[i] for i in range(len(j))) for a in range(3)]
            for k in range(3):
                estimate = math.fsum(vectors[i][k] * math.fsum(vectors[i][a] * score[a] for a in range(3)) / values[i] for i in range(3))
                spread[k] += estimate**2
        bound = ident.analyse(BED, ("qin",))["relative_standard_error_percent"]
        for total, expected in zip(spread, bound):
            self.assertAlmostEqual(100 * math.sqrt(total / trials) / expected, 1.0, delta=0.05)

    def test_report(self):
        text = ident.render(ident.study())
        self.assertIn("无法单独确定", text)


if __name__ == "__main__":
    unittest.main()
