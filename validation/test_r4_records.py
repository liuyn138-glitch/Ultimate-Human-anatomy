"""Strict copies keep every finite value, and both endpoint conventions are exact on known tubes."""

import json
import math
import shutil
import subprocess
import unittest
from pathlib import Path

import r4_records as records


def leaves(x, path=()):
    if isinstance(x, dict):
        for k, v in x.items():
            yield from leaves(v, (*path, k))
    elif isinstance(x, list):
        for i, v in enumerate(x):
            yield from leaves(v, (*path, i))
    else:
        yield path, x


def refuse(token):
    raise ValueError(token)


class Strict(unittest.TestCase):
    def test_copies_are_strict_and_complete(self):
        for name, count in records.SOURCES.items():
            with self.subTest(name=name):
                copy = json.loads((records.RESULTS / f"{name}_strict.json").read_text(encoding="utf-8"), parse_constant=refuse)
                old = dict(leaves(json.loads((records.RESULTS / f"{name}.json").read_text(encoding="utf-8"))))
                new = dict(leaves(copy["data"]))
                self.assertEqual(list(old), list(new))
                listed = {r["path"] for r in copy["replaced"]}
                gone = {records.pointer(p) for p, v in old.items() if isinstance(v, float) and not math.isfinite(v)}
                self.assertEqual((listed, len(listed)), (gone, count))
                for p, v in old.items():
                    if records.pointer(p) in listed:
                        self.assertIsNone(new[p])
                    else:
                        self.assertEqual((type(new[p]), new[p]), (type(v), v))
                self.assertTrue(all(r["reason"] for r in copy["replaced"]))
                self.assertEqual(copy["human_review"], "pending")

    @unittest.skipUnless(shutil.which("node"), "Node not installed")
    def test_javascript_agrees(self):
        script = Path(__file__).with_name("strict_json.mjs")
        for name, count in records.SOURCES.items():
            done = subprocess.run(["node", str(script), str(records.RESULTS / f"{name}.json"), str(records.RESULTS / f"{name}_strict.json")], capture_output=True, text=True, timeout=60)
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            seen = json.loads(done.stdout)
            self.assertEqual((seen["historical_refused_by_JSON_parse"], seen["replaced"]), (True, count))
            self.assertGreater(seen["values_preserved"], 1000)

    def test_stored_files_are_current(self):
        self.assertEqual(records.main([]), 0)


class Endpoints(unittest.TestCase):
    def test_straight_tube(self):
        """Ten sections of a 3 mm tube: 10 mm as bins, 9 mm between the centres."""
        made = records.line_integrals([float(i) for i in range(10)], [3.0] * 10)
        per_m = 8 * 4e-3 / (math.pi * 0.003 ** 4) * 1e-6 / 133.322387415
        self.assertAlmostEqual(made["resistance"]["bins"] / (0.010 * per_m), 1, places=12)
        self.assertAlmostEqual(made["resistance"]["trapezoid"] / (0.009 * per_m), 1, places=12)
        self.assertAlmostEqual(made["inertance"]["change_percent"], -10, places=10)

    def test_difference_is_half_of_both_end_bins(self):
        for row in records.endpoints()["vessels"]:
            if row["accepted"] == row["sections"]:
                for k in ("resistance", "inertance"):
                    self.assertAlmostEqual((row[k]["bins"] - row[k]["trapezoid"]) / row[k]["half_end_bins"], 1, places=9)

    def test_published_values_are_the_bin_convention(self):
        rows = records.endpoints()["vessels"]
        self.assertEqual(len(rows), 24)
        self.assertLess(max(abs(x) for r in rows for x in r["difference_from_published"].values()), 1e-3)


if __name__ == "__main__":
    unittest.main()
