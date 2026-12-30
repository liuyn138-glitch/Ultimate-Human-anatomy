"""Tests for the audit of published experiment statistics."""

from __future__ import annotations

import copy
import json
import tempfile
import unittest
from pathlib import Path

import cross_audit
from spec import CASES


def published() -> dict:
    """A file in the primary's format, generated from the independent reference."""
    def entry(bed, steps=240, amplitude=15.0, pv=5.0):
        base = {"bed": {"rp": bed.rp, "rd": bed.rd, "c": bed.c}, "steps": steps, "amplitude_mmHg": amplitude, "pv_mmHg": pv}
        return {**base, **cross_audit.expected(base), "periodic_error_mmHg": 0.0}

    left = CASES["left_rp_x2"]["L"]
    series = [entry(left, n) for n in (60, 120)]
    series[1]["observed_order"] = cross_audit.observed_order(*(e["max_pressure_error_mmHg"] for e in series))
    return {"cases": {"shifted": {"L": entry(left, pv=16.0)}, "constant": {"L": entry(left, amplitude=0.0)}},
            "refinements": {"L": series},
            "steady_LR_ml_s": {"left_rp_x2": {"dp_90": [7.5, 9.0], "total_18": [18 * 10 / 22, 18 * 12 / 22]}}}


class CrossAudit(unittest.TestCase):
    def verdict(self, data: dict) -> dict:
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "e.json"
            path.write_text(json.dumps(data), encoding="utf-8")
            return cross_audit.run(path)

    def test_consistent_file_passes(self):
        result = self.verdict(published())
        self.assertEqual((result["verdict"], result["failed"], result["not_covered"]), ("PASS", [], []))
        self.assertGreater(result["compared"], 40)

    def test_altered_or_unknown_statistics_fail(self):
        changes = {
            "mean": lambda d: d["cases"]["shifted"]["L"].update(mean_in=7.500001),
            "range": lambda d: d["cases"]["shifted"]["L"]["inlet_range_ml_s"].__setitem__(1, 10.9),
            "order": lambda d: d["refinements"]["L"][1].update(observed_order=1.0),
            "steady": lambda d: d["steady_LR_ml_s"]["left_rp_x2"]["total_18"].reverse(),
            "round-off": lambda d: d["cases"]["constant"]["L"].update(periodic_error_mmHg=1e-6),
            "unknown": lambda d: d["cases"]["constant"]["L"].update(new_metric=1.0),
        }
        for name, change in changes.items():
            with self.subTest(name=name):
                data = copy.deepcopy(published())
                change(data)
                self.assertEqual(self.verdict(data)["verdict"], "FAIL")


if __name__ == "__main__":
    unittest.main()
