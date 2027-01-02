"""The review recovers known beds, and its comparison notices every kind of change in a replay."""

import ast
import copy
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

HAVE = importlib.util.find_spec("numpy") is not None and importlib.util.find_spec("scipy") is not None
if HAVE:
    import numpy as np

    import r5a_review as review


@unittest.skipUnless(HAVE, "NumPy and SciPy not installed")
class Review(unittest.TestCase):
    def test_imports_nothing_under_review(self):
        tree = ast.parse(Path(review.__file__).read_text(encoding="utf-8"))
        modules = {a.name.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names} | {n.module.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
        self.assertFalse(modules & {"hh", "tools"})

    def test_fits_recover_known_beds(self):
        rng = np.random.default_rng(0)
        p = 10 * (1 + 0.1 * rng.standard_normal((50, 1))) / np.arange(1, 11) * np.exp(0.4j * np.arange(1, 11))
        for bed in review.TRUTH:
            h = review.admittance(*bed)
            self.assertLess(np.abs(review.fit_contract(p, p * h, bed[0] + bed[1]) / h - 1).max(), 1e-10)
            resistance, fitted = review.fit_split(p, p * h)
            self.assertAlmostEqual(resistance / (bed[0] + bed[1]), 1, places=9)
            self.assertLess(np.abs(fitted / h - 1).max(), 1e-9)

    def test_scores_by_hand(self):
        q = np.array([[1.0], [3.0], [2.0]])
        s = review.skills(np.array([[1.0], [2.0], [2.0]]), q)
        self.assertAlmostEqual(s["E"] ** 2, 1 / 14)
        self.assertAlmostEqual(s["S_c"], 1 - (2 / 3) / 2)
        self.assertAlmostEqual(s["S_delta"], 1 - 2 / 5)
        self.assertIsNone(review.skills(q, np.ones((3, 1)))["S_c"])

    def test_fixed_parts(self):
        for part in (review.aggregates, review.projection, review.offset, review.other_causes, review.time_direction):
            self.assertEqual(part()["status"], review.PASS, part.__name__)
        self.assertEqual(review.template_identity()["status"], review.MISSED)
        f2 = review.nested_decisions()
        self.assertEqual((f2["inconsistent"], len(f2["ties_published_as_true"])), ([], 2))

    def test_phase_controls_rebuilt_from_the_protocol(self):
        numbers, meaning = review.phase_controls()
        self.assertEqual((numbers["status"], numbers["noisy_clock_only_successes"], numbers["boolean_differences"]), (review.PASS, "24/24", []))
        self.assertEqual(meaning["status"], review.PASS)

    def test_replay_comparison_notices_changes(self):
        published = review.load("sweep")
        def check(change) -> dict:
            d = copy.deepcopy(published)
            change(d["trials"])
            with tempfile.TemporaryDirectory() as folder:
                (Path(folder) / "sweep.json").write_text(json.dumps(d), encoding="utf-8")
                return review.replay("test", Path(folder))
        self.assertEqual(check(lambda t: t.reverse())["status"], review.PASS)      # order carries no meaning
        def drop(t): del t[3]
        def mask(t): t[3]["fit"]["harmonics"][2]["keep"] = False
        def status(t): t[3]["fit"]["models"]["RCR"]["status"] = "FAILED"
        def missing(t): t[3]["scores"]["RCR"]["values"]["S_c"] = None
        def start(t): t[3]["fit"]["models"]["RCR"]["starts"][5]["accepted"] = False
        def number(t): t[3]["scores"]["free"]["values"]["E"] += 1e-7
        def parameter(t): t[3]["fit"]["models"]["RCR"]["parameters"]["Rp"] *= 1 + 1e-5
        for change in (drop, mask, status, missing, start, number, parameter):
            with self.subTest(change=change.__name__):
                self.assertEqual(check(change)["status"], review.FAIL)


if __name__ == "__main__":
    unittest.main()
