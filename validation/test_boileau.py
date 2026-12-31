"""Checks of the published benchmark data and of its error measures."""

import json
import math
import unittest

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
        cls.store = json.loads(boileau.STORE.read_text(encoding="utf-8"))["cases"]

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
        """The DCG column was printed with a shift of one row; one aortic number is a misprint."""
        for name, case in self.store.items():
            for i, code in enumerate(boileau.CODES[1:], 1):
                for q in boileau.QUANTITIES:
                    for m in boileau.METRICS:
                        if (name, code, q, m) == ("aorta", "STM", "q", "dias"):
                            continue
                        self.assertAlmostEqual(case["codes"][code]["errors"][q][m], case["published"][q][m][i], delta=0.012, msg=f"{name} {code} {q} {m}")
            self.assertLessEqual(case["table_check"]["numbers_compared"] - case["table_check"]["within_rounding"], 5)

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
