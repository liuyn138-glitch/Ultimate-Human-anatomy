"""Checks of the published benchmark data and of its error measures."""

import json
import math
import tempfile
import unittest
from pathlib import Path
from unittest import mock

try:
    import numpy as np

    import boileau
    from artery import ML
except ImportError:
    np = None


@unittest.skipIf(np is None, "NumPy not installed")
class Benchmark(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.store = boileau.load()["cases"]

    def test_error_measures_by_hand(self):
        ref = {q: [1.0, 2.0, 4.0] for q in boileau.QUANTITIES}
        own = {q: [1.1, 2.0, 3.0] for q in boileau.QUANTITIES}
        e = boileau.errors(own, ref)
        self.assertAlmostEqual(e["p"]["rms"], 100 * math.sqrt((0.1 ** 2 + 0.25 ** 2) / 3))
        self.assertAlmostEqual(e["q"]["rms"], 100 * math.sqrt((0.025 ** 2 + 0.25 ** 2) / 3))
        for q, dias in (("p", 10), ("q", 2.5)):
            self.assertAlmostEqual(e[q]["max"], 25)
            self.assertAlmostEqual(e[q]["sys"], -25)
            self.assertAlmostEqual(e[q]["dias"], dias)

    def test_stored_curves_return_the_printed_tables(self):
        """Every number, without exception. The DCG column needs a shift of one row."""
        for name, case in self.store.items():
            for i, code in enumerate(boileau.CODES[1:], 1):
                for q in boileau.QUANTITIES:
                    for m in boileau.METRICS:
                        self.assertAlmostEqual(case["codes"][code]["errors"][q][m], case["published"][q][m][i], delta=0.012, msg=f"{name} {code} {q} {m}")
            self.assertLess(case["table_check"]["largest_difference"], 0.012)
        self.assertEqual([c["table_check"]["within_rounding"] for c in self.store.values()], [93, 92])

    def test_correction_is_versioned_and_the_import_untouched(self):
        raw, change = boileau.load(corrected=False), json.loads(boileau.CORRECTIONS.read_text(encoding="utf-8"))
        self.assertEqual(raw["cases"]["aorta"]["published"]["q"]["dias"], [2.75, 2.67, 3.09, 3.48, 2.67, 12.95])
        self.assertEqual(self.store["aorta"]["published"]["q"]["dias"], [2.75, 2.67, 3.09, 3.48, 2.67, 2.95])
        self.assertAlmostEqual(change["corrections"][0]["recomputed"], 2.95, delta=0.005)
        for name, case in self.store.items():  # nothing else changes, and the chosen origin stays
            before = raw["cases"][name]
            self.assertEqual({k: v for k, v in case.items() if k not in ("published", "table_check")}, {k: v for k, v in before.items() if k not in ("published", "table_check")})
            for check in (case["table_check"], before["table_check"]):
                scan = check["mean_difference_by_offset_ms"]
                self.assertEqual(int(min(scan, key=scan.get)), round(1000 * case["offset_s"]))

    def test_correction_refuses_another_file(self):
        change = json.loads(boileau.CORRECTIONS.read_text(encoding="utf-8"))
        for field, value in (("applies_to_sha256", "0" * 64), ("from", 2.0)):
            bad = json.loads(json.dumps(change))
            (bad if field in bad else bad["corrections"][0])[field] = value
            with tempfile.TemporaryDirectory() as folder, self.subTest(field=field):
                path = Path(folder) / "c.json"
                path.write_text(json.dumps(bad), encoding="utf-8")
                with mock.patch.object(boileau, "CORRECTIONS", path), self.assertRaises(ValueError):
                    boileau.load()

    def test_inflow_series(self):
        for case in self.store.values():
            f, period = case["inflow"], case["period_s"]
            t = np.arange(200) * period / 200
            q = np.array([boileau.inflow(case, x) for x in t]) / ML
            self.assertAlmostEqual(q.mean(), f["scale"] * f["mean"], places=9)
            self.assertAlmostEqual(boileau.inflow(case, 0.3), boileau.inflow(case, 0.3 + period), places=15)

    def test_sampling_recovers_a_known_signal(self):
        case = self.store["carotid"]
        time = np.arange(0, 4 * case["period_s"], 1e-4)
        wave = np.sin(2 * np.pi * time / case["period_s"])
        got = boileau.sample(time, dict.fromkeys(boileau.QUANTITIES, wave), case, case["offset_s"])["p"]
        expected = np.sin(2 * np.pi * (case["last_cycle_s"] + case["offset_s"] + 0.001 * np.arange(len(got))) / case["period_s"])
        self.assertLess(np.abs(got - expected).max(), 1e-6)

    def test_coarse_run_lies_among_the_codes(self):
        done = boileau.compare("carotid", cells=12)
        for q in boileau.QUANTITIES:
            low, high = done["range_of_codes"][q]["rms"]
            self.assertTrue(low / 1.1 <= done["errors"][q]["rms"] <= 1.1 * high, q)
        self.assertLess(done["volume_error"], 1e-10)


if __name__ == "__main__":
    unittest.main()
