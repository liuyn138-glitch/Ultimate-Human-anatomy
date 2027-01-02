"""Contract of the R5B reference, ledger, scorer and adapter on small synthetic cases."""

import ast
import copy
import importlib.util
import json
import math
import sys
import unittest
from pathlib import Path
from unittest import mock

HAVE = importlib.util.find_spec("numpy") is not None and importlib.util.find_spec("scipy") is not None
HERE = Path(__file__).resolve().parent
if HAVE:
    import numpy as np

    import forecast_cases as cases
    import forecast_reference as reference
    import forecast_score as scoring
    import forecast_study as study
    from forecast_adapter import CandidateError, drive


@unittest.skipUnless(HAVE, "NumPy and SciPy not installed")
class Forecasts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.unit = cases.make("t", "storage", 7)
        cls.training = cls.unit.flow[:, :cases.CUTOFF]
        cls.engine = reference.run("t", cls.unit.pressure, cls.training)
        cls.scored = scoring.score(cls.unit, cls.engine.ledger, cls.engine.marks)

    def test_every_origin_after_the_cutoff_is_sealed_at_its_announcement(self):
        after = [m for m in self.engine.marks if m >= cases.CUTOFF]
        self.assertEqual([r["announced"] for r in self.engine.ledger], after)
        self.assertTrue(all(r["last_input"] == r["announced"] and r["valid"] for r in self.engine.ledger))
        self.assertEqual(self.scored["faults"], [])
        self.assertEqual(set(self.engine.ledger[0]["values"]["a"]["next_event"]), set(reference.MODELS))

    def test_same_ledger_for_every_chunk_size_and_after_a_snapshot(self):
        whole = json.dumps(self.engine.ledger)
        self.assertEqual(json.dumps(reference.run("t", self.unit.pressure, self.training, 997).ledger), whole)
        part = reference.Engine("t", self.training)
        part.push(self.unit.pressure[:70_001])
        copy_ = part.snapshot()
        part.push(np.full(3000, 90.0))           # the original goes another way
        copy_.push(self.unit.pressure[70_001:])
        self.assertEqual(json.dumps(copy_.ledger), whole)

    def test_later_samples_never_change_a_sealed_record(self):
        m = self.engine.ledger[20]["announced"] + 1
        before = study.records_before(self.engine, m)
        for name, rest in study.futures(self.unit.pressure, m, np.random.default_rng(0)).items():
            with self.subTest(future=name):
                other = reference.run("t", np.concatenate([self.unit.pressure[:m], rest]), self.training)
                self.assertEqual(study.records_before(other, m), before)

    def test_one_sample_of_lookahead_is_noticed(self):
        m = self.engine.ledger[20]["announced"] + 1
        outputs = []
        for rest in (self.unit.pressure[m:], study.futures(self.unit.pressure, m, np.random.default_rng(0))["one later sample"]):
            whole = np.concatenate([self.unit.pressure[:m], rest])
            leaky = study.Peeking("t", self.training, whole)
            leaky.push(whole[:m])
            outputs.append(study.records_before(leaky, m))
        self.assertNotEqual(*outputs)

    def test_flow_after_the_cutoff_is_refused(self):
        with self.assertRaises(ValueError):
            reference.Engine("t", self.unit.flow)
        self.assertFalse(hasattr(self.engine, "flow"))

    def test_calibration_uses_no_window_that_crosses_the_cutoff(self):
        """Changing the last training samples must not matter when no complete window reaches them."""
        marks = [m for m in self.engine.marks if m < cases.CUTOFF]
        last = max(m for m in marks if m + reference.REACH < cases.CUTOFF)
        changed = self.training.copy()
        changed[:, max(last + 300, marks[marks.index(last) + 1]) + 1:] += 50
        self.assertEqual(reference.run("t", self.unit.pressure, changed).model.digest, self.engine.model.digest)
        changed[:, last + 5] += 50
        self.assertNotEqual(reference.run("t", self.unit.pressure, changed).model.digest, self.engine.model.digest)

    def test_cutoff_does_not_move_with_the_length_of_the_record(self):
        for samples in (90_000, 140_000):
            unit = cases.make("t", "storage", 7, samples=samples)
            ledger = reference.run("t", unit.pressure, unit.flow[:, :cases.CUTOFF]).ledger
            n = min(len(ledger), len(self.engine.ledger))
            self.assertGreater(n, 80)
            self.assertEqual(json.dumps(ledger[:n]), json.dumps(self.engine.ledger[:n]))

    def test_missing_pressure_makes_it_abstain_and_recover(self):
        p = self.unit.pressure.copy()
        p[80_000:80_400] = math.nan
        engine = reference.run("t", p, self.training)
        states = {r["announced"]: r for r in engine.ledger}
        near = [r for b, r in states.items() if 80_400 <= b < 80_700]
        self.assertTrue(near and all(not r["valid"] and r["values"] == {} and "missing" in r["reason"] for r in near))
        self.assertTrue(all(r["valid"] for b, r in states.items() if b > 81_200))
        gaps = scoring.score(self.unit, engine.ledger, engine.marks)
        self.assertGreater(gaps["abstained"] + gaps["missed"], 1)
        self.assertLess(gaps["horizons"]["next_event"]["coverage"], self.scored["horizons"]["next_event"]["coverage"])

    def test_too_little_training_gives_no_forecast(self):
        flat = np.concatenate([np.full(50_000, 80.0), self.unit.pressure[50_000:]])
        ledger = reference.run("t", flat, self.training).ledger
        self.assertTrue(ledger and all(not r["valid"] and "training origins" in r["reason"] for r in ledger))

    # --- scorer -----------------------------------------------------------

    def test_outcome_and_skill_by_hand(self):
        part = self.scored["horizons"]["next_event"]
        marks, flow = self.engine.marks, self.unit.flow
        pairs = scoring.assign(self.unit.onsets, marks)
        used = [marks[j] for k, j in pairs.items() if self.unit.onsets[k] >= cases.CUTOFF and k + 1 < len(self.unit.onsets) and self.unit.onsets[k + 1] + scoring.LATEST < cases.NOMINAL]
        records, following = {r["announced"]: r for r in self.engine.ledger}, dict(zip(marks, marks[1:]))
        truth = np.array([flow[0, b + 1:following[b] + 1].mean() for b in used])
        errors = {m: np.array([records[b]["values"]["a"]["next_event"][m] for b in used]) - truth for m in ("continuous", "strong")}
        self.assertEqual(part["scored"], len(used))
        self.assertAlmostEqual(part["channels"]["a"]["models"]["strong"]["rmse"], float(np.sqrt((errors["strong"] ** 2).mean())), places=12)
        self.assertAlmostEqual(part["channels"]["a"]["skills"]["predictive_gain"]["value"], 1 - float((errors["continuous"] ** 2).sum() / (errors["strong"] ** 2).sum()), places=10)

    def test_invalid_denominators_give_null_and_a_reason(self):
        y = np.array([1.0, 2.0])
        self.assertEqual(scoring.skill(y, y, y), (None, "the baseline has no error"))
        self.assertEqual(scoring.skill(y[:0], y[:0], y[:0]), (None, "no scored origin"))
        self.assertEqual(scoring.skill(np.array([math.nan, 1]), y + 1, y)[0], None)
        self.assertEqual(scoring.skill(y + 1, y + 1 + 1e-13, y), (0.0, None))  # a tie is exactly zero

    def test_altered_ledgers_are_rejected(self):
        def edited(change):
            ledger = copy.deepcopy(self.engine.ledger)
            change(ledger)
            return scoring.audit_ledger(ledger, "t", self.unit.pressure)
        def rewrite(l): l[5]["values"]["a"]["next_event"]["continuous"] += 1e-9
        def drop(l): del l[5]
        def backdate(l): l[5]["announced"] -= 20
        def later_input(l): l[5]["last_input"] += 1
        def swap(l): l[5], l[6] = l[6], l[5]
        for change in (rewrite, drop, backdate, later_input, swap):
            with self.subTest(change=change.__name__):
                self.assertTrue(edited(change))
        self.assertEqual(scoring.audit_ledger(self.engine.ledger, "t", self.unit.pressure), [])
        self.assertTrue(scoring.audit_ledger(self.engine.ledger, "t", self.unit.pressure + 1e-9))

    def test_missed_false_and_late_announcements_are_counted(self):
        onsets, announced = np.array([1000, 1300, 1600, 1900]), [1010, 1450, 1650, 1905]
        self.assertEqual(scoring.assign(onsets, announced), {0: 0, 2: 2, 3: 3})
        marks = [m for m in self.engine.marks if m != self.engine.ledger[10]["announced"]]
        ledger = [r for r in self.engine.ledger if r["announced"] in marks]
        s = scoring.score(self.unit, ledger, marks)
        self.assertEqual(s["missed"], self.scored["missed"] + 1)
        self.assertEqual(s["horizons"]["next_event"]["long_windows"], 1)
        self.assertTrue(s["faults"])  # the gap in the numbering and the seal is visible

    def test_decision_needs_all_units_and_coverage(self):
        unit = self.scored
        self.assertEqual(scoring.decide([unit] * 6)["status"], "SCORED")
        self.assertEqual(scoring.decide([unit] * 5)["status"], "INVALID")
        poor = copy.deepcopy(unit)
        poor["horizons"]["next_event"]["coverage"] = 0.94
        broken = copy.deepcopy(unit)
        broken["horizons"]["next_event"]["skills"]["state_vs_reset"] = None
        for bad in (poor, broken, {**unit, "false": 100}, {**unit, "faults": ["x"]}):
            d = scoring.decide([unit] * 5 + [bad])
            self.assertEqual((d["status"], d["predictive_gain"], d["state_attribution"]), ("INVALID", None, None))

    def test_margin_is_strict_and_physiology_is_never_decided(self):
        unit = copy.deepcopy(self.scored)
        for value, expected in ((scoring.MARGIN, False), (scoring.MARGIN + 1e-6, True), (0.0, False)):
            unit["horizons"]["next_event"]["skills"] = dict.fromkeys(scoring.COMPARISONS, value)
            d = scoring.decide([unit] * 6)
            self.assertEqual((d["predictive_gain"], d["state_attribution"], d["physiology"]), (expected, expected, "NOT_IDENTIFIABLE"))

    def test_equality_with_the_margin_is_not_a_gain(self):
        """0.0625 is exact in binary, so the mean of six equal skills is the margin itself."""
        unit = copy.deepcopy(self.scored)
        unit["horizons"]["next_event"]["skills"] = dict.fromkeys(scoring.COMPARISONS, 0.0625)
        with mock.patch.object(scoring, "MARGIN", 0.0625):
            d = scoring.decide([unit] * 6)
        self.assertEqual((d["lower_bound"]["predictive_gain"], d["predictive_gain"], d["state_attribution"]), (0.0625, False, False))

    def test_online_store_follows_the_exact_solution(self):
        """tau z' = p - z for a pressure that is linear between samples, integrated independently."""
        n, p = self.engine.n, self.unit.pressure
        for tau, (z, _) in self.engine.states.items():
            k = np.arange(max(0, n - int(40 * tau * cases.RATE)), n + 1)
            h = cases.STEP / tau
            # Integral of exp(-(t_n - t)/tau) p dt/tau, segment by segment, by 6-point Gauss-Legendre.
            x, w = np.polynomial.legendre.leggauss(6)
            u = (x + 1) / 2
            inner = (p[k[:-1], None] * (1 - u) + p[k[1:], None] * u) * np.exp(-h * (1 - u)) @ (w / 2) * h
            exact = float((inner * np.exp(-h * (n - k[1:]))).sum() + p[k[0]] * math.exp(-h * (n - k[0])))
            self.assertAlmostEqual(z, exact, delta=1e-8)

    def test_digest_of_the_scorer_equals_that_of_the_engine(self):
        """Two independent implementations of the input digest."""
        digest = reference.Digest()
        wanted, seen = {0, 998, 999, 1000, 2500}, {}
        for n, p in enumerate(self.unit.pressure[:2501].tolist()):
            digest.push(p)
            if n in wanted:
                seen[n] = digest.value()
        self.assertEqual(scoring.prefix_digests(self.unit.pressure, list(wanted)), seen)

    # --- cases, memory, separation ------------------------------------------

    def test_cases_are_reproducible_and_extendable(self):
        for m in cases.MECHANISMS:
            a, b = cases.make("x", m, 3, samples=5000), cases.make("x", m, 3, samples=9000)
            self.assertTrue(np.array_equal(a.pressure, b.pressure[:5000]) and np.array_equal(a.flow, b.flow[:, :5000]), m)
            self.assertFalse(np.array_equal(a.pressure, cases.make("x", m, 4, samples=5000).pressure))

    def test_fixed_experiments(self):
        for run in (study.detectors, study.memory_formula, study.indistinguishable):
            self.assertEqual(run()["status"], "PASS", run.__name__)

    def test_reference_and_scorer_import_no_production_code_and_not_each_other(self):
        for name in ("forecast_cases", "forecast_reference", "forecast_score", "forecast_adapter", "forecast_study"):
            tree = ast.parse((HERE / f"{name}.py").read_text(encoding="utf-8"))
            modules = {a.name.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names} | {n.module.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
            self.assertFalse(modules & {"hh", "tools", "healthhub", "primary_driver", "renal_pulse"}, name)
            if name == "forecast_score":
                self.assertNotIn("forecast_reference", modules)
            if name == "forecast_reference":
                self.assertNotIn("forecast_score", modules)

    def test_freeze_covers_these_files(self):
        if study.FREEZE["files"]:
            self.assertEqual(study.frozen_files(), study.FREEZE["files"])


CHILD = '''
import sys
sys.path.insert(0, {folder!r})
import json
from forecast_adapter import serve
class Engine:
    def __init__(self, unit, flow): self.ledger, self.n = [], -1
    def push(self, values):
        self.n += len(values)
        {body}
serve(Engine)
'''


@unittest.skipUnless(HAVE, "NumPy and SciPy not installed")
class Process(unittest.TestCase):
    def child(self, body: str) -> list[str]:
        return [sys.executable, "-c", CHILD.format(folder=str(HERE), body=body)]

    def test_late_or_early_records_and_bad_answers_stop_the_run(self):
        unit = cases.make("p", "clock", 1, samples=3000)
        self.assertEqual(drive(self.child("pass"), unit, 1000, cutoff=1000), [])
        for body in ("self.ledger.append({'origin': 'p:0', 'announced': self.n - 1000})", "self.ledger.append({'origin': 'p:0', 'announced': self.n + 1})", "raise SystemExit(1)", "print('noise')"):
            with self.subTest(body=body), self.assertRaises(CandidateError):
                drive(self.child(body), unit, 1000, cutoff=1000)


    def test_a_well_behaved_candidate_is_scored_at_its_own_origins(self):
        """The reference plays the candidate; compared with itself its skill is exactly zero."""
        r = study.candidate_unit(([sys.executable, str(HERE / "forecast_adapter.py"), "--serve-reference"], "c", "storage", 3, "continuous"))
        self.assertEqual((r["faults"], r["prefix_violations"]), ([], 0))
        skills = r["horizons"]["next_event"]["skills"]
        self.assertEqual(skills["against_reference"], 0.0)
        self.assertGreater(skills["predictive_gain"], 0)
        self.assertIsNone(skills["state_vs_reset"])  # no matched variant was supplied

    def test_a_candidate_that_reads_to_the_end_of_the_message_is_caught(self):
        body = """
import sys
sys.path.insert(0, {folder!r})
from forecast_adapter import serve
from forecast_reference import Engine
class Leaky(Engine):
    def push(self, values):
        self.end = float(values[-1])
        super().push(values)
    def _outlook(self, x, b):
        path, length = super()._outlook(x, b)
        return path + 1e-3 * self.end, length
serve(Leaky)
""".format(folder=str(HERE))
        r = study.candidate_unit(([sys.executable, "-c", body], "c", "clock", 3, "continuous"))
        self.assertGreater(r["prefix_violations"], 1)

    def test_candidate_seeds_depend_on_the_full_commit(self):
        a, b = study.candidate_seeds("0" * 40), study.candidate_seeds("0" * 39 + "1")
        self.assertEqual(a, study.candidate_seeds("0" * 40))
        self.assertFalse({s for v in a.values() for s in v} & {s for v in b.values() for s in v})
        with self.assertRaises(ValueError):
            study.candidate_seeds("abc1234")


if __name__ == "__main__":
    unittest.main()
