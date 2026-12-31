"""Tests for the conservation audit, the CSV reader, the validator and the studies."""

from __future__ import annotations

import ast
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import check
import conservation as cons
import convergence
import experiments
import primary_driver
from dataset import InputError, read_csv, read_summary, reference_dataset, write_csv
from discrete_reference import transfer_solution
from spec import CASES, COLUMNS, DRIVE, STEPS, Bed

HERE = Path(__file__).resolve().parent
EXAMPLES = HERE.parent / "examples"
LEFT = CASES["left_rp_x2"]["L"]


def branch(bed: Bed, n: int = STEPS) -> list[dict]:
    return [{"pa_mmHg": DRIVE.pv + DRIVE.dp_at_step(k, n), "pv_mmHg": DRIVE.pv, "pc_mmHg": s.pc,
             "qin_ml_s": s.qin, "qout_ml_s": s.qout, "storage_ml_s": s.storage}
            for k, s in enumerate(transfer_solution(bed, DRIVE, n), start=1)]


class Conservation(unittest.TestCase):
    def test_exact_solution_balances(self):
        rows = branch(LEFT)
        self.assertLess(cons.worst(cons.reconstruct(rows, LEFT, 1.0).residual)[0], 1e-11)
        self.assertLess(cons.worst(cons.recorded_residual(rows, LEFT, 1.0))[0], 1e-11)
        self.assertLess(abs(cons.periodic_closure(rows, LEFT, 1.0)), 1e-12)

    def test_instantaneous_inflow_and_outflow_differ(self):
        """A compliant compartment stores blood; only the cycle integrals agree."""
        rows = branch(CASES["symmetric"]["L"])
        gap = [r["qin_ml_s"] - r["qout_ml_s"] for r in rows]
        self.assertGreater(cons.worst(gap)[0], 5.0)
        self.assertLess(abs(cons.cycle_volume(gap, 1.0)), 1e-12)

    def test_wrong_compliance_breaks_the_balance_but_not_the_mean(self):
        rows = branch(LEFT)
        wrong = Bed(LEFT.rp, LEFT.rd, 0.1)
        self.assertGreater(cons.worst(cons.recorded_residual(rows, wrong, 1.0))[0], 0.1)
        self.assertAlmostEqual(cons.mean(cons.column(rows, "qin_ml_s")), 7.5, places=12)

    def test_startup_transient_is_not_periodic(self):
        """Marching from rest balances at every step yet is not a periodic orbit."""
        n, h, x, rows = STEPS, 1.0 / STEPS, 0.0, []
        mu = h / LEFT.tau
        for k in range(1, n + 1):
            dp = DRIVE.dp_at_step(k, n)
            x = (x + mu * (LEFT.rd / LEFT.total_resistance) * dp) / (1 + mu)
            rows.append({"pa_mmHg": 5 + dp, "pv_mmHg": 5.0, "pc_mmHg": 5 + x,
                         "qin_ml_s": (dp - x) / LEFT.rp, "qout_ml_s": x / LEFT.rd})
        residual = cons.recorded_residual(rows, LEFT, 1.0)
        self.assertLess(cons.worst(residual[1:])[0], 1e-11)
        self.assertGreater(abs(residual[0]), 1.0)
        self.assertGreater(abs(cons.periodic_closure(rows, LEFT, 1.0)), 1.0)

    def test_implied_parameters_recover_the_bed(self):
        implied = cons.implied_parameters(branch(LEFT), 1.0)
        for name in ("rp", "rd", "c"):
            self.assertAlmostEqual(implied[name], getattr(LEFT, name), places=10)


class Reader(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.path = Path(self.dir.name) / "x.csv"

    def codes(self, text: str) -> set[str]:
        self.path.write_text(text, encoding="utf-8")
        return {p.code for p in read_csv(self.path).problems}

    def test_committed_file_is_clean(self):
        table = read_csv(EXAMPLES / "renal.csv")
        self.assertEqual(table.problems, [])
        self.assertEqual(len(table.rows), 960)
        self.assertEqual(len(table.branches), 4)

    def test_malformed_inputs(self):
        header = ",".join(COLUMNS)
        self.assertEqual(self.codes(""), {"E_HEADER"})
        self.assertEqual(self.codes("a,b\n"), {"E_HEADER"})
        self.assertIn("E_PARSE", self.codes(header + "\nsymmetric,L,1\n"))
        self.assertIn("E_PARSE", self.codes(header + "\nsymmetric,L,1.0" + ",0" * 8 + "\n"))
        self.assertIn("E_PARSE", self.codes(header + "\nsymmetric,L,1,abc" + ",0" * 7 + "\n"))
        self.assertIn("E_NONFINITE", self.codes(header + "\nsymmetric,L,1,nan" + ",0" * 7 + "\n"))
        self.assertIn("E_UNKNOWN_KEY", self.codes(header + "\nother,L,1" + ",0" * 8 + "\n"))
        self.assertIn("E_UNKNOWN_KEY", self.codes(header + "\nsymmetric,L,241" + ",0" * 8 + "\n"))

    def test_unreadable_inputs(self):
        with self.assertRaises(InputError):
            read_csv(Path(self.dir.name) / "absent.csv")
        self.path.write_bytes(b"\xff\xfe\x00")
        with self.assertRaises(InputError):
            read_csv(self.path)
        self.path.write_text("{", encoding="utf-8")
        with self.assertRaises(InputError):
            read_summary(self.path)
        self.path.write_text('{"a": NaN, "b": 1, "b": 2}', encoding="utf-8")
        _, problems = read_summary(self.path)
        self.assertEqual({p.code for p in problems}, {"E_NONFINITE", "E_SUMMARY_SCHEMA"})


class Validator(unittest.TestCase):
    def test_committed_benchmark_passes(self):
        result = check.run_audit(EXAMPLES / "renal.csv", EXAMPLES / "summary.json")
        self.assertEqual(result["verdict"], "PASS", result["error_codes"])
        self.assertEqual(result["counts"]["NOT_RUN"], 0)
        means = {(b["case"], b["side"]): b["mean_in_ml_s"] for b in result["branches"]}
        for key, value in {("symmetric", "L"): 9, ("symmetric", "R"): 9,
                           ("left_rp_x2", "L"): 7.5, ("left_rp_x2", "R"): 9}.items():
            self.assertAlmostEqual(means[key], value, delta=1e-9)
        json.dumps(result, allow_nan=False)
        self.assertIn("通过", check.render_report(result))

    def test_independently_generated_dataset_passes(self):
        """Positive control: the validator does not depend on primary output."""
        with tempfile.TemporaryDirectory() as d:
            rows, summary = reference_dataset()
            write_csv(Path(d) / "a.csv", rows)
            (Path(d) / "a.json").write_text(json.dumps(summary), encoding="utf-8")
            result = check.run_audit(Path(d) / "a.csv", Path(d) / "a.json")
            self.assertEqual(result["error_codes"], [])

    def test_runs_without_the_primary_implementation(self):
        """Fresh directory holding only validation/*.py and the two inputs."""
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "validation").mkdir()
            for name in ("check.py", "spec.py", "dataset.py", "conservation.py",
                         "analytical_reference.py", "discrete_reference.py"):
                shutil.copy(HERE / name, root / "validation" / name)
            shutil.copytree(EXAMPLES, root / "examples")
            command = [sys.executable, "validation/check.py", "--csv", "examples/renal.csv",
                       "--summary", "examples/summary.json", "--out", "build/claude/audit-01"]
            environment = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
            first = subprocess.run(command, cwd=root, capture_output=True, text=True, env=environment)
            self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
            self.assertTrue((root / "build/claude/audit-01/audit.json").is_file())
            again = subprocess.run(command, cwd=root, capture_output=True, text=True, env=environment)
            self.assertEqual(again.returncode, 2, "an existing audit must not be overwritten")
            (root / "bad.json").write_text("not json", encoding="utf-8")
            command[command.index("examples/summary.json")] = "bad.json"
            command[-1] = "build/claude/audit-02"
            broken = subprocess.run(command, cwd=root, capture_output=True, text=True, env=environment)
            self.assertEqual(broken.returncode, 2)
            record = json.loads((root / "build/claude/audit-02/audit.json").read_text(encoding="utf-8"))
            self.assertEqual(record["error_codes"], ["E_INPUT"])

    def test_reference_modules_never_import_the_primary(self):
        for name in ("check", "spec", "dataset", "conservation", "analytical_reference",
                     "discrete_reference", "atlas_check"):
            path = HERE / f"{name}.py"
            if not path.exists():
                continue
            imported = set()
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(node, ast.Import):
                    imported |= {alias.name.split(".")[0] for alias in node.names}
                elif isinstance(node, ast.ImportFrom):
                    imported.add((node.module or "").split(".")[0])
            self.assertFalse(imported & {"hh", "healthhub", "primary_driver", "tools"}, name)

    def test_every_reported_code_is_documented(self):
        self.assertTrue(set(check.BRANCH_CODES) | set(check.STRUCTURE_CODES) <= set(check.CODES))


class Studies(unittest.TestCase):
    def test_reference_convergence_is_first_order(self):
        result = convergence.study(with_primary=False)
        self.assertEqual(result["verdict"], "PASS")
        self.assertEqual(result["primary_steps_tested"], [])
        orders = [r["order"] for r in result["table"] if r["order"] is not None]
        self.assertEqual(len(orders), 4 * 3 * 3)
        self.assertTrue(all(0.95 < p < 1.05 for p in orders))

    def test_convergence_study_detects_a_wrong_order(self):
        """A constant bias destroys first-order convergence and must be flagged."""
        samples = convergence.reference_samples((60, 120, 240, 480))
        for n in samples:
            samples[n][("symmetric", "L")]["pc"] = [v + 0.05 for v in samples[n][("symmetric", "L")]["pc"]]
        rows = convergence.error_table("reference", samples)
        self.assertIn("FAIL", {r["status"] for r in rows if r["case"] == "symmetric" and r["side"] == "L"})

    def test_reference_experiments(self):
        result = experiments.run(with_primary=False)
        self.assertEqual(result["verdict"], "PASS")
        self.assertEqual({r["primary_status"] for r in result["dynamic"]}, {"NOT_RUN"})

    @unittest.skipUnless(primary_driver.available(), "primary implementation not present")
    def test_primary_black_box(self):
        study = convergence.study(with_primary=True)
        self.assertEqual(study["verdict"], "PASS")
        self.assertEqual(study["primary_steps_tested"], [60, 120, 240, 480])
        result = experiments.run(with_primary=True)
        self.assertEqual(result["verdict"], "PASS")

    @unittest.skipUnless(primary_driver.available(), "primary implementation not present")
    def test_committed_examples_are_reproducible_from_the_primary(self):
        with tempfile.TemporaryDirectory() as d:
            csv_path, _ = primary_driver.generate(Path(d) / "out", STEPS)
            fresh, committed = read_csv(csv_path).rows, read_csv(EXAMPLES / "renal.csv").rows
            for a, b in zip(fresh, committed, strict=True):
                for name in a:
                    if isinstance(a[name], float):
                        self.assertLess(abs(a[name] - b[name]), 1e-11, name)
                    else:
                        self.assertEqual(a[name], b[name])


if __name__ == "__main__":
    unittest.main()
