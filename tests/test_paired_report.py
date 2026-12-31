"""Offline data integrity checks for the joint end-plane study."""
from copy import deepcopy
from importlib.util import find_spec
from pathlib import Path
import json
import tempfile
import unittest


@unittest.skipUnless(find_spec("numpy"), "paired end report needs NumPy")
class PairReport(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from tools.paired_report import SOURCES, DATA, LABELS, read
        cls.data = {k: read(DATA / (k + ".json")) for k in SOURCES}
        cls.ports = read(LABELS)

    def test_locked_classifications(self):
        from tools.paired_report import comparison
        rows, report = comparison(self.data, self.ports)
        self.assertEqual(len(rows), 900)
        self.assertEqual(report["direct_comparisons"], 9900)
        self.assertEqual(report["intersecting_pairs"], 1920)
        self.assertEqual(report["recuts"], 238680)
        self.assertEqual(report["bands_differ"], 0)
        self.assertEqual(report["separations_differ"], 0)
        self.assertLess(report["q8_relative_max"], 1e-12)
        failures = {(v["segment"], v["inlet"], v["outlet"]) for v in rows
                    if v["standard_status"] == "crossing"}
        self.assertEqual(failures, {("RRV", 1, j) for j in range(15)})
        self.assertEqual(sum(r["standard_status"] == "under_0.1" for r in rows), 165)

    def test_reject_erased_failure_spurious_distance_and_reordered_trial(self):
        from tools.paired_report import comparison
        for changes in ({"separated": True}, {"watch_gap_mm": 0.01}, {"inlet": 4},
                        {"conflicts": {}}, {"volume_mm3": 1.}):
            data = deepcopy(self.data)
            r = next(r for r in data["standard"]["rows"] if r["conflicts"])
            r.update(changes)
            with self.assertRaises(ValueError):
                comparison(data, self.ports)

    def test_independent_evidence_must_match(self):
        from tools.paired_report import comparison
        for key, edits in (("volumes", {"q8_mm3": 0.1}), ("contacts", {"hits": 1}),
                           ("contacts", {"tested": 10}), ("support", {"shift_mm": .4})):
            data = deepcopy(self.data)
            data[key]["rows"][0].update(edits)
            with self.assertRaises(ValueError):
                comparison(data, self.ports)
        data = deepcopy(self.data)
        data["fine"]["rows"].pop()
        with self.assertRaises(ValueError):
            comparison(data, self.ports)

    def test_conflicting_resolution_does_not_get_a_single_color(self):
        from tools.paired_report import application, comparison
        rows, summary = comparison(self.data, self.ports)
        summary["bands_differ"] = 1
        with self.assertRaises(ValueError):
            application(rows, summary, self.data["support"]["rows"], {})

    def test_archived_app_and_table_reproduce(self):
        from tools.paired_report import DATA, write
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory)
            write(DATA, out)
            for k in ("metrics.json", "trials.csv", "paired-ends.html", "cut.svg"):
                self.assertEqual((DATA / k).read_bytes(), (out / k).read_bytes(), k)
            with self.assertRaises(ValueError):
                write(DATA, out)
            metrics = json.loads((out / "metrics.json").read_bytes())
            offline = json.loads((DATA / "browser.json").read_bytes())
            self.assertEqual(offline["html_sha256"], metrics["html_sha256"])
            self.assertEqual(offline["checked_levels"], 2700)
            self.assertFalse(offline["errors_or_network_requests"])
