"""Tests for the R3 artery with its RCR bed."""

from __future__ import annotations

import importlib.util
import math
import tempfile
import unittest
import xml.etree.ElementTree as ElementTree
from dataclasses import replace
from pathlib import Path

HAVE_NUMPY = importlib.util.find_spec("numpy") is not None
if HAVE_NUMPY:
    import numpy as np

    import artery as ar
    import artery_study as study
    import crosscheck_svoned as svoned
    from spec import CASES, DRIVE, ParameterError


@unittest.skipUnless(HAVE_NUMPY, "NumPy not installed")
class Parameters(unittest.TestCase):
    def test_invalid_values_are_rejected(self):
        v, bed = study.CAROTID_VESSEL, study.CAROTID_BED
        for name, bad in (("length", 0), ("area", -1), ("beta", math.nan), ("mu", -1), ("zeta", -1), ("alpha", 0.9), ("alpha", 1.5), ("rho", None)):
            with self.subTest(name=name, bad=bad), self.assertRaises(ParameterError):
                replace(v, **{name: bad})
        for bad in ({"r1": -1}, {"c": -1}, {"r1": 0, "r2": 0}):
            with self.subTest(bad=bad), self.assertRaises(ParameterError):
                replace(bed, **bad)
        for bad in ({}, {"flow": abs, "pressure": abs}, {"flow": abs, "cells": 3}, {"flow": abs, "steps": 0}, {"flow": abs, "dt": 0}):
            with self.subTest(bad=sorted(bad)), self.assertRaises(ParameterError):
                ar.solve(v, bed, **{"cells": 8, "dt": 1e-4, "steps": 2, **bad})
        with self.assertRaises(ParameterError):
            v.area_at(-2 * v.beta)

    def test_wall_law_is_consistent(self):
        """c^2 and the momentum potential must be derivatives of the same pressure law."""
        v = study.CAROTID_VESSEL
        for stretch in (0.8, 1.0, 1.3):
            a, d = v.area * stretch, v.area * 1e-6
            slope = (v.pressure(a + d) - v.pressure(a - d)) / (2 * d)
            self.assertAlmostEqual(v.speed_squared(a) / (a / v.rho * slope), 1, places=8)
            self.assertAlmostEqual((v.potential(a + d) - v.potential(a - d)) / (2 * d) / v.speed_squared(a), 1, places=8)
            self.assertAlmostEqual(v.area_at(v.pressure(a)) / a, 1, places=12)

    def test_contract_units(self):
        bed = CASES["left_rp_x2"]["L"]
        t = ar.Terminal.from_bed(bed, 5.0)
        self.assertAlmostEqual(t.r1 / 1.33322387415e8, bed.rp, places=9)
        self.assertAlmostEqual(t.c * 1.33322387415e8, bed.c, places=12)
        self.assertAlmostEqual(t.p_out, 666.611937, places=5)
        self.assertAlmostEqual(t.r2 * t.c, bed.rd * bed.c, places=12)


@unittest.skipUnless(HAVE_NUMPY, "NumPy not installed")
class Solver(unittest.TestCase):
    def test_rest_and_steady_flow_are_kept(self):
        v, bed = study.CAROTID_VESSEL, study.CAROTID_BED
        r = ar.solve(v, bed, cells=16, dt=5e-4, steps=200, flow=lambda t: 0.0)
        self.assertEqual(float(np.abs(r.q_out).max()), 0.0)
        q = 6.5e-6
        r = ar.solve(v, bed, cells=16, dt=5e-4, steps=28000, flow=lambda t: q)
        self.assertAlmostEqual(r.q_bed[-1] / q, 1, places=9)
        self.assertAlmostEqual(r.p_out[-1] / (q * (bed.r1 + bed.r2)), 1, places=9)
        # Poiseuille loss along the vessel, corrected for nothing: the area hardly varies.
        a = v.area_at(float(r.p_mid[-1]))
        loss = 8 * math.pi * v.mu * q * v.length / a ** 2
        self.assertAlmostEqual((r.p_in[-1] - r.p_out[-1]) / loss, 1, delta=0.01)

    def test_too_large_time_step_is_refused(self):
        v = study.CAROTID_VESSEL
        with self.assertRaises(ArithmeticError), np.errstate(invalid="ignore"):
            ar.solve(v, study.CAROTID_BED, cells=32, dt=1.3 * v.length / 32 / math.sqrt(v.speed_squared(v.area)), steps=60, flow=lambda t: 1e-6)

    def test_quick_experiments_pass(self):
        for run in (study.conservation, study.reflection, study.when_waves_matter):
            with self.subTest(run=run.__name__):
                self.assertEqual(run()["status"], "PASS")

    def test_carotid_case_on_a_coarse_grid(self):
        self.assertEqual(study.carotid(48)["status"], "PASS")

    def test_momentum_factor_changes_the_answer(self):
        """4/3 instead of 1 is visible, so the comparison codes must use matching values."""
        n = ar.steps_for(study.CAROTID_VESSEL, 24, 1.1)
        p = [ar.solve(replace(study.CAROTID_VESSEL, alpha=a), study.CAROTID_BED, cells=24, dt=1.1 / n, steps=2 * n, flow=study.carotid_inlet).last(n).p_in for a in (1.0, 4 / 3)]
        self.assertGreater(float(np.abs(p[0] - p[1]).max()), 5.0)


@unittest.skipUnless(HAVE_NUMPY, "NumPy not installed")
class Line(unittest.TestCase):
    def test_limits(self):
        v, bed = study.RENAL, ar.Terminal.from_bed(CASES["symmetric"]["L"], DRIVE.pv)
        w = DRIVE.omega
        short = ar.line_response(replace(v, length=1e-7), bed.impedance(w), w)
        self.assertAlmostEqual(short.p_in / bed.impedance(w), 1, places=5)
        zc = ar.line_response(v, 1.0, w).characteristic
        self.assertAlmostEqual(abs(ar.line_response(v, zc, w).reflection), 0, places=12)
        self.assertAlmostEqual(ar.line_response(v, zc, w).p_in / zc, 1, places=12)
        quick = ar.line_response(replace(v, mu=0.0), zc, w)
        self.assertAlmostEqual(quick.characteristic.real / v.impedance(), 1, places=12)
        self.assertAlmostEqual(w / quick.propagation.imag, study.WAVE_SPEED, places=9)


@unittest.skipUnless(HAVE_NUMPY, "NumPy not installed")
class Tools(unittest.TestCase):
    def test_input_deck_and_missing_solver(self):
        deck = svoned.deck(0.001)
        self.assertIn("SOLVEROPTIONS 0.001 1 4400 2 INLET FLOW", deck)
        self.assertIn("LINEAR 1.06 0.04", deck)
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(svoned.main(["--solver", folder + "/none", "--out", folder + "/x"]), 3)

    def test_figure_is_valid_xml(self):
        data = {"experiments": [study.when_waves_matter(), {"id": "R3-8", "curves": {"p": [11.0, 16.5, 11.0]}}]}
        self.assertTrue(ElementTree.fromstring(study.figure(data)).tag.endswith("svg"))
        self.assertTrue((Path(study.__file__).parent / "data/LICENSE.openBF").is_file())


if __name__ == "__main__":
    unittest.main()
