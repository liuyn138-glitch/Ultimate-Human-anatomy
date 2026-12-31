"""Closed-loop tests of the R5 tools on synthetic recordings; no animal data is needed."""

import importlib.util
import math
import tempfile
import unittest
from pathlib import Path

HAVE = importlib.util.find_spec("numpy") is not None and importlib.util.find_spec("scipy") is not None
if HAVE:
    import numpy as np

    import renal_pulse as rp


def recording(rp_: float, rd: float, c: float, delay_ms: int, floor: float = 0.0, noise: float = 0.0, seconds: int = 200):
    """Pressure with a variable heart rate and slow drift, driving p - floor = Rp q + pc, C pc' = q - pc/Rd."""
    rng = np.random.default_rng(5)
    lengths = np.rint(1000 * (0.3 + 0.02 * np.sin(np.arange(seconds * 4) / 9) + 0.006 * rng.normal(size=seconds * 4))).astype(int)
    edges = np.concatenate([[0], np.cumsum(lengths)])
    edges = edges[edges < seconds * 1000]
    n = edges[-1] + 1
    t = np.arange(n) / 1000
    beat = np.interp(np.arange(n), edges, np.arange(len(edges)))
    p = 75 + 4 * np.sin(2 * math.pi * 0.1 * t) + sum(a * np.sin(2 * math.pi * k * beat + f) for k, a, f in
                                                     ((1, 12, 0.2), (2, 5, 1.1), (3, 2, 2), (4, 1, 0.5), (5, 0.7, 1), (6, 0.5, 2), (7, 0.4, 0), (8, 0.3, 1), (9, 0.2, 2), (10, 0.2, 0)))
    # Exact step for a pressure that is linear between samples.
    a, h = (1 / rp_ + 1 / rd) / c, 1e-3
    decay, u = math.exp(-a * h), (p - floor) / (rp_ * c)
    w1 = (1 - decay) / a
    w2 = (h - w1) / a / h
    pc = np.empty(n)
    pc[0] = u[0] / a
    for k in range(n - 1):
        pc[k + 1] = decay * pc[k] + (w1 - w2) * u[k] + w2 * u[k + 1]
    q = (p - floor - pc) / rp_
    q = np.concatenate([np.full(delay_ms, q[0]), q])[:n]
    q += noise * rng.normal(size=n)
    return rp.beats(p, edges), rp.beats(q, edges), float(np.median(np.diff(edges))) / 1000


@unittest.skipUnless(HAVE, "NumPy and SciPy not installed")
class Tools(unittest.TestCase):
    def test_coefficients_of_a_known_wave(self):
        n = np.arange(1501)
        s = 3 + 2 * np.cos(2 * math.pi * n / 300 + 0.7) + 0.5 * np.cos(2 * math.pi * 4 * n / 300 - 1) + n * 0.001
        rows = rp.beats(s, np.arange(0, 1501, 300))
        self.assertEqual(rows.shape, (5, 1 + rp.HARMONICS))
        self.assertAlmostEqual(abs(rows[2, 1] - 2 * np.exp(0.7j)), 0, places=9)
        self.assertAlmostEqual(abs(rows[2, 4] - 0.5 * np.exp(-1j)), 0, places=9)
        self.assertLess(np.abs(rows[:, [2, 3, 5]]).max(), 1e-9)

    def test_known_bed_and_delay_are_recovered(self):
        true = (18.0, 60.0, 0.0012)
        p, q, period = recording(*true, delay_ms=6, noise=0.02)
        r = rp.compare(p, q, period)
        found = r["models"]["RCR, delay"]
        self.assertAlmostEqual(found["rp_share"] * r["resistance"] / true[0], 1, delta=0.05)
        self.assertAlmostEqual(found["compliance"] / true[2], 1, delta=0.08)
        self.assertAlmostEqual(found["delay_ms"], 6, delta=0.4)
        self.assertLess(found["error"], 0.08)
        for row in r["models"].values():  # structure and remainder add up in squares
            self.assertAlmostEqual(row["error"], math.hypot(row["misfit"], r["without_structure"]), delta=0.01)
        plain = r["models"]["RCR"]
        self.assertEqual(plain["delay_ms"], 0)
        self.assertGreater(plain["error"], 1.5 * found["error"])
        self.assertGreater(abs(plain["compliance"] / true[2] - 1), 0.15)
        self.assertAlmostEqual(r["models"]["RCR, delay, own static level"]["dynamic_over_static"], 1, delta=0.06)

    def test_pressure_floor_shows_as_lower_dynamic_resistance(self):
        """With 25 mmHg taken off the driving pressure, Rp + Rd is 78 and mean p over mean q is 117."""
        p, q, period = recording(18.0, 60.0, 0.0012, delay_ms=0, floor=25.0)
        r = rp.compare(p, q, period)
        free, tied = r["models"]["RCR, delay, own static level"], r["models"]["RCR, delay"]
        self.assertAlmostEqual(free["dynamic_over_static"], 50 / 75, delta=0.05)
        self.assertGreater(tied["error"], 2 * free["error"])

    def test_only_the_development_animal_is_opened(self):
        s = rp.SOURCE
        self.assertEqual(set(s["development"]) | set(s["confirmation"]), set(s["rabbits"]))
        self.assertFalse(set(s["development"]) & set(s["confirmation"]))
        for r in s["rabbits"].values():
            self.assertEqual(sorted(r["recordings"]), list("123456"))
            for e in [r["reflex"], *(x[k] for x in r["recordings"].values() for k in ("data", "beats"))]:
                self.assertRegex(e["md5"], r"^[0-9a-f]{32}$")
        asked, original = [], rp.fetch
        rp.fetch = lambda entry, folder: asked.append(entry["name"]) or (_ for _ in ()).throw(ValueError("closed"))
        try:
            with tempfile.TemporaryDirectory() as folder:
                self.assertEqual(rp.main(["--data", folder, "--out", folder + "/out"]), 3)
        finally:
            rp.fetch = original
        self.assertTrue(asked and all("716" in name for name in asked))

    def test_changed_file_is_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "1").write_text("other")
            with self.assertRaisesRegex(ValueError, "checksum"):
                rp.fetch({"id": 1, "name": "x", "md5": "0" * 32}, Path(folder))


if __name__ == "__main__":
    unittest.main()
