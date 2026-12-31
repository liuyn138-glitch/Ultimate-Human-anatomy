import json
import math
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from hh.experiments import (UNITS, checked_bed, discrete_step, experiment, flow_color,
                            measure, validate_wave)
from hh.renal import Bed, simulate


class Experiments(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name)
        simulate(self.out)

    def test_units_and_parameters(self):
        self.assertEqual(checked_bed({"c": .12}, UNITS), Bed())
        for key, wrong in [("rp", "Pa"), ("flow", "L/min"), ("time", "ms"), ("c", "1/Pa")]:
            with self.assertRaises(ValueError):
                checked_bed({}, {**UNITS, key: wrong})

    def test_swap_refinement_and_dc(self):
        experiment(self.out)
        report = json.loads((self.out/"experiments.json").read_text())
        self.assertTrue(report["synthetic"])
        for side, mean in zip("LR", [9, 7.5]):
            self.assertAlmostEqual(report["cases"]["swapped"][side]["mean_in"], mean)
            self.assertAlmostEqual(report["cases"]["constant"][side]["max_pressure_error_mmHg"], 0)
            self.assertEqual(report["cases"]["shift_plus_11"][side]["max_invariance_error_ml_s"], 0)
            for row in report["refinements"][side][1:]:
                self.assertAlmostEqual(row["observed_order"], 1, delta=.02)
                self.assertLess(row["cyclic_balance_ml_s"], 1e-9)
        self.assertAlmostEqual(sum(report["steady_LR_ml_s"]["left_rp_x2"]["total_18"]), 18)
        self.assertEqual(len(ET.parse(self.out/"renal.svg").findall(".//{*}polyline")), 4)

    def test_initial_condition(self):
        rows, s = measure(Bed(), 240)
        r = rows[0]
        self.assertAlmostEqual((r["pc_mmHg"]-s["t0_pc_mmHg"])*.12*240,
                               r["qin_ml_s"]-r["qout_ml_s"])
        self.assertLess(abs(s["t0_pc_mmHg"]-s["t0_exact_mmHg"]), .08)

    def test_signal_mapping(self):
        self.assertEqual([discrete_step(f, 240) for f in [1, 2, 30, 31]], [240, 8, 232, 240])
        with self.assertRaises(ValueError):
            discrete_step(1, 241)
        self.assertEqual(flow_color(-3), flow_color(0))
        self.assertEqual(flow_color(19), flow_color(18))
        with self.assertRaises(ValueError):
            flow_color(math.nan)

    def test_tampered_signal_table(self):
        f = self.out/"renal.csv"
        original = f.read_text()
        for src, dst in [("qin_ml_s", "qin_L_min"), ("left_rp_x2,L,", "left_rp_x2,R,"),
                         ("symmetric,L,1,", "symmetric,L,2,"), (",5.0,", ",nan,")]:
            data = original.replace(src, dst, 1)
            self.assertTrue(data != original)
            f.write_text(data)
            with self.assertRaises(ValueError):
                validate_wave(self.out)
        f.unlink()
        with self.assertRaises(FileNotFoundError):
            validate_wave(self.out)
