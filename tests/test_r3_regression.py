"""An aggregate PASS alone is insufficient, even with the original sample count."""
from importlib.util import find_spec
import math
from pathlib import Path
import unittest

from tools.compare_release import ROOT, read, check_suite, compare_audits, same_scene_report

if find_spec("numpy") and find_spec("vtkmodules"):
    import numpy as np
    from research.renal_lumen.verdict_mean import (classify, probe, UnsupportedConvention,
                                                  compare_ratio, CALIBRATION, measure)
    from research.renal_lumen.volume_vtk import encode
    from research.renal_lumen.volume import shape


class Evidence(unittest.TestCase):
    def test_hidden_omission_or_skip_or_digest(self):
        source = ROOT/"reports/codex/lumen/volume/formal-suite.json"
        check_suite(read(source), "r2", complete=True)
        for fault in ("input", "r2", "viewer", "skip", "svzerod"):
            doc = read(source)
            if fault == "input":
                doc["inputs"]["examples/renal.csv"] = "a"*64
            elif fault == "skip":
                doc["stages"]["unit/test_bayes"]["skipped"] = 1
            elif fault == "viewer":
                for name in list(doc["stages"]):
                    if name.startswith("viewer/"):
                        doc["stages"].pop(name)
                doc["not_run"]["viewer"] = "not installed"
            else:
                doc["stages"].pop(fault)
            self.assertEqual(doc["verdict"], "PASS")
            with self.subTest(fault=fault), self.assertRaises(ValueError):
                check_suite(doc, "r2", complete=True)

    def test_cloud_r3_is_distinct_and_fail_closed(self):
        src = ROOT/"reports/codex/lumen/volume/formal-suite.json"

        def fixture():
            # A constructed profile for rejection tests. Not evidence of actual execution.
            obj = read(src)
            for name, count in (("artery", 11), ("boileau", 5)):
                obj["stages"]["unit/test_"+name] = dict(status="PASS", exit=0, tests=count, skipped=0)
                obj["unit_tests"] += count
            for name in ("r3", "svoned"):
                obj["stages"][name] = dict(status="PASS", exit=0)
            return obj

        check_suite(fixture(), "r3", complete=True)
        with self.assertRaises(ValueError):
            check_suite(read(src), "r3")
        with self.assertRaises(ValueError):
            check_suite(fixture(), "r2")
        x = fixture()
        x["stages"].pop("svoned")
        x["not_run"]["svoned"] = "BLOCKED_TOOL"
        check_suite(x, "r3")
        with self.assertRaises(ValueError):
            check_suite(x, "r3", complete=True)
        for name in ("r3", "r2", "svoned", "unit/test_artery", "unit/test_boileau"):
            for fault in ("missing", "exit", "status"):
                x = fixture()
                if fault == "missing":
                    x["stages"].pop(name)
                else:
                    x["stages"][name][fault] = 1 if fault == "exit" else "INCOMPLETE"
                with self.subTest(name=name, fault=fault), self.assertRaises(ValueError):
                    check_suite(x, "r3")
        x = fixture()
        x["stages"]["unit/test_boileau"]["skipped"] = 1
        with self.assertRaises(ValueError):
            check_suite(x, "r3")
        x = fixture()
        x["stages"]["unit/test_boileau"]["tests"] += 1
        x["stages"]["unit/test_artery"]["tests"] -= 1
        with self.assertRaises(ValueError):
            check_suite(x, "r3")

    def test_cloud_r4_keeps_previous_stages_and_ct_boundary(self):
        def fixture():
            x = read(ROOT/"reports/codex/lumen/volume/formal-suite.json")
            for name, n in (("artery", 11), ("boileau", 5), ("lumen", 14)):
                x["stages"]["unit/test_"+name] = dict(status="PASS", exit=0, tests=n, skipped=0)
                x["unit_tests"] += n
            for name in ("r3", "svoned", "r4", "vmtk"):
                x["stages"][name] = dict(status="PASS", exit=0)
            return x

        check_suite(fixture(), "r4", complete=True)
        with self.assertRaises(ValueError):
            check_suite(fixture(), "r3")
        with self.assertRaises(ValueError):
            check_suite(fixture(), "r5-pilot")
        pilot = fixture()
        pilot["stages"]["unit/test_renal_pulse"] = dict(status="PASS", exit=0, tests=5, skipped=0)
        pilot["unit_tests"] += 5
        check_suite(pilot, "r5-pilot", complete=True)
        with self.assertRaises(ValueError):
            check_suite(pilot, "r4")
        pilot["stages"]["unit/test_renal_pulse"]["skipped"] = 1
        with self.assertRaises(ValueError):
            check_suite(pilot, "r5-pilot")
        for key in ("r3", "r4", "vmtk", "svoned", "unit/test_lumen"):
            x = fixture()
            del x["stages"][key]
            with self.subTest(key=key), self.assertRaises(ValueError):
                check_suite(x, "r4")
            x["not_run"][key] = "omitted"
            with self.assertRaises(ValueError):
                check_suite(x, "r4", complete=True)
            if key in {"vmtk", "svoned"}:
                check_suite(x, "r4")
            else:
                with self.assertRaises(ValueError):
                    check_suite(x, "r4")
        x = fixture()
        for name in ("vmtk", "r4"):
            del x["stages"][name]
            x["not_run"][name] = "no CT"
        check_suite(x, "r4")
        x["stages"]["unit/test_lumen"]["skipped"] = 1
        with self.assertRaises(ValueError):
            check_suite(x, "r4")

    def test_wrong_scope_before_reading_files(self):
        doc = read(ROOT/"reports/claude/results/v010/body_scene.json")
        with self.assertRaises(ValueError):
            same_scene_report(doc, Path("renal.blend"), "renal")

    def test_body_exception_cannot_hide_a_new_failure(self):
        src = ROOT/"reports/claude/results/v010/body_atlas.json"
        ref, other = read(src), read(src)
        self.assertEqual([r["code"] for r in ref["checks"] if r["status"] == "FAIL"], ["G_PAIRS"])
        old = next(r for r in other["checks"] if r["status"] == "FAIL")
        new = next(r for r in other["checks"] if r["status"] == "PASS")
        old["status"], new["status"] = "PASS", "FAIL"
        with self.assertRaises(ValueError):
            compare_audits(ref, other, "body", Path("."))


@unittest.skipUnless(find_spec("numpy") and find_spec("vtkmodules"), "requires NumPy and VTK")
class Verdict(unittest.TestCase):
    def test_both_calibrations_and_orientation(self):
        for points, volume, sum_sq in CALIBRATION:
            x = np.array(points, float)
            cell = np.arange(4).reshape(1, 4)
            v, q = shape(x, cell)
            self.assertAlmostEqual(v[0], volume)
            self.assertAlmostEqual(q[0], 12*(3*volume)**(2/3)/sum_sq)
            inv = cell[:, [1, 0, 2, 3]]
            ds = encode(x, inv, {"id": np.arange(1)}, {"p": np.arange(4)})
            self.assertLess(measure(ds, "Volume")[0], 0)
            with self.assertRaisesRegex(ValueError, "inverted"):
                shape(x, inv)

    def test_convention_is_fixed_and_both_probes_required(self):
        report = probe(encode)
        a, b = report["probes"]
        for mode in ("q", "power"):
            self.assertEqual(classify("fixture", [a[mode], b[mode]])["convention"], mode)
            with self.assertRaisesRegex(ValueError, "quality check"):
                compare_ratio(np.array([a["q"], b["power"]]), np.array([a["q"], b["q"]]), mode)
        for bad in ([1., 1.], [a["power"], b["q"]], [a["q"], math.nan], [0., b["power"]]):
            with self.assertRaises(UnsupportedConvention) as exc:
                classify("custom", bad)
            self.assertEqual(exc.exception.report["convention"], "unsupported")
            self.assertEqual(exc.exception.report["vtk"], "custom")

    def test_zero_nan_and_corrupted_fields_rejected(self):
        for val in (0., math.nan, math.inf, 0.761):
            with self.assertRaises(ValueError):
                compare_ratio(np.array([val]), np.array([.76]), "q")
        with self.assertRaises(ValueError):
            compare_ratio(np.ones(2), np.ones(1), "power")
