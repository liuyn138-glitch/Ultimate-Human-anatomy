"""Offline tests of the independent path, failure reporting and public exchange."""
import importlib.util
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from hh.r5a import CFG, CHANNELS, ROOT, Unavailable, no_network, strict_load
from tools.r5a.exchange import Table, check, export, read_csv

HAVE = all(importlib.util.find_spec(n) for n in ("numpy", "scipy"))
if HAVE:
    import numpy as np
    from hh.r5a.beats import harmonics
    from hh.r5a.counterexamples import failures, one_tone
    from hh.r5a.explore import fir, independent_reference, phase_counterexample
    from hh.r5a.synthetic import example
    from tools.r5a import reference, source, sweep
    from tools.r5a.study import Package


class Exchange(unittest.TestCase):
    def setUp(self):
        self.table = Table("synthetic")
        self.table.add("clean", "held_out", "equal", "RCR", "E", .2)
        self.table.add("flat", "held_out", "equal", "RCR", "E", None, "1", "INVALID", "no power")
        self.table.add("clean", "held_out", "equal", "RCR", "strict", True)

    def test_roundtrip_preserves_types_and_missing(self):
        j, c = export(self.table.rows)
        self.assertNotIn(b"\r", c)
        self.assertEqual(read_csv(c), strict_load(j))
        self.assertIn(b",true,", c)
        self.assertIn(b",,1,INVALID,no power,", c)
        with self.assertRaises(Unavailable):
            read_csv(c.replace(b"no power", b""))

    def test_reject_duplicates_nan_false_zeros_privacy_and_spreadsheet_formulas(self):
        rows = self.table.rows
        with self.assertRaises(Unavailable):
            check(rows+rows[:1])
        for update in (dict(value=np_nan()), dict(status="INVALID", reason="failure", value=0),
                       dict(subject="716"), dict(model="=@"), dict(config_sha256="a"*64),
                       dict(status="MISSING"), dict(other="bad"), dict(channel="side")):
            with self.subTest(field=update), self.assertRaises(Unavailable):
                check([dict(rows[0], **update)])

    def test_no_network_hook(self):
        for action in ("socket.getaddrinfo", "socket.connect", "urllib.Request"):
            with self.assertRaisesRegex(Unavailable, "offline"):
                no_network(action, ())

    def test_command_refuses_overwrite(self):
        with tempfile.TemporaryDirectory() as target:
            out = subprocess.run([sys.executable, "-m", "hh.r5a", "synthetic", "--out", target],
                                 cwd=ROOT, capture_output=True)
            self.assertEqual(out.returncode, 2)
            self.assertIn("fresh", strict_load(out.stderr)["reason"])
            self.assertEqual(list(Path(target).iterdir()), [])


def np_nan():
    return float("nan")


@unittest.skipUnless(HAVE, "requires NumPy and SciPy")
class Isolation(unittest.TestCase):
    def test_only_pinned_files_and_identity(self):
        entries = source.allowed()
        self.assertEqual(set(source.SHA), {57290117, 57290330})
        for ent in entries:
            with self.assertRaisesRegex(Unavailable, "size"):
                source.check(b"", ent)
        with self.assertRaises(Unavailable):
            source.Redirect(0)
        with self.assertRaises(Unavailable):
            source.Redirect(entries[0]["id"]).redirect_request(
                None, None, 302, None, None, "https://example.org/other")

    def test_no_file_lookup_or_fetch_after_pause(self):
        with patch.object(source, "Path") as path, patch.object(source, "build_opener") as open_url:
            for fetch in (True, False):
                with self.assertRaisesRegex(Unavailable, "licence"):
                    source.access_files(None, fetch=fetch)
            path.assert_not_called()
            open_url.assert_not_called()

    def test_cli_rejects_before_output_creation(self):
        for argv in (["cache-716"], ["development", "--out", "unused"]):
            with tempfile.TemporaryDirectory() as scratch:
                out = subprocess.run([sys.executable, "-m", "hh.r5a", *argv, "--cache", scratch],
                                     cwd=ROOT, capture_output=True)
                self.assertEqual(out.returncode, 2)
                self.assertIn("licence", strict_load(out.stderr)["reason"])
                self.assertEqual(list(Path(scratch).iterdir()), [])

    def test_bundle_is_write_once(self):
        with tempfile.TemporaryDirectory() as name:
            out = Path(name)/"test"
            pkg = Package(out, "synthetic")
            pkg.json("file", {"ok": True})
            with self.assertRaises(Unavailable):
                pkg.json("file", {})
            with self.assertRaises(FileExistsError):
                Package(out, "synthetic")
            with self.assertRaises(Unavailable):
                pkg.save("../bad", b"")


@unittest.skipUnless(HAVE, "requires NumPy and SciPy")
class IndependentChecks(unittest.TestCase):
    def test_sums_match_fft_for_odd_even_unequal_beats(self):
        rng = np.random.default_rng(83458)
        x = rng.normal(size=1000)
        edges = np.array([0, 301, 666, 996])
        np.testing.assert_allclose(reference.sums(x, edges), harmonics(x, edges), atol=3.e-15)

    def test_projection_does_not_need_optimizer_coordinates(self):
        p, q, t = example("high")
        w = np.arange(1, 11)*(2*np.pi/t)
        for i, ch in enumerate(CHANNELS):
            truth = CFG["synthetic"]["truth"][i]
            H, fitted = reference.profile(p[:100, 1:], q[ch][:100, 1:], w, truth["rp"]+truth["rd"])
            np.testing.assert_allclose(H*p[100:, 1:], q[ch][100:, 1:], rtol=1.e-6)
            self.assertAlmostEqual(fitted["Rp"], truth["rp"], places=4)
            self.assertLess(fitted["training_sse"], 1.e-12)

    def test_bias_without_error_and_resolving_excitation(self):
        row = one_tone()
        model = row["fit"]["models"]["delay"]
        self.assertEqual((model["rank"], model["dimension"]), (2, 3))
        for s in row["examples"]:
            self.assertLess(s["E"], 1.e-12)
        self.assertGreater(row["examples"][2]["E_second_tone"], .1)
        self.assertLess(row["examples"][2]["Rp"], row["examples"][0]["Rp"]/2)
        self.assertIsNone(row["scores"]["free"]["values"]["E_all10"])

    def test_injected_errors_are_not_numbers(self):
        rejected = failures()
        self.assertEqual(len(rejected), 8)
        for item in rejected.values():
            self.assertIsNone(item["value"])
            self.assertTrue(item["reason"])
        self.assertTrue(all(not trial["accepted"] for trial in rejected["optimizer_injected"]["starts"]))

    def test_true_memory_and_memoryless_counterfactuals(self):
        rows = independent_reference()
        self.assertLess(rows["storage"]["continuous"]["within"], 1.e-12)
        self.assertGreater(rows["storage"]["reset"]["within"], .1)
        self.assertEqual(rows["instantaneous"]["R"]["within"], 0.)
        self.assertGreater(rows["instantaneous"]["continuous"]["within"], 1.)

    def test_fir_orientation_and_causality(self):
        p = np.random.default_rng(756).normal(size=1500)
        y = np.zeros_like(p)
        y[29:] = p[:-29] + 8.
        observed = fir(p, y[:1000], 1000)
        np.testing.assert_allclose(observed, y[1000:], atol=1.e-5)
        p[1200:] += 100.
        np.testing.assert_array_equal(fir(p, y[:1000], 1000)[:200], observed[:200])

    def test_shared_jitter_is_not_physiological_variation(self):
        for d in phase_counterexample().values():
            self.assertAlmostEqual(d["RCR"]["S_c"], 1.)
            self.assertGreater(d["rotate_template"]["S_c"], .8)
            self.assertLess(abs(d["template"]["S_delta"]), 1.e-10)

    def test_sweep_coverage_and_units(self):
        jobs = sweep.jobs()
        self.assertEqual(len(jobs), 232)
        self.assertEqual(len(set(jobs)), len(jobs))
        rows = sweep.describe([sweep.one(("delay_ms", -6, 4))])
        self.assertAlmostEqual(rows[1]["fitted_delay_ms_median"], -6., places=7)
        self.assertLess(rows[1]["E_median"], 1.e-10)
        self.assertEqual(rows[0]["total_starts"], 12)
