"""Fault injection into a small temporary copy of the exchange, never into shared evidence."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from hh.r5a import Unavailable
from tools.r5a import replay, verify


class Replay(unittest.TestCase):
    def test_closed_mathematical_experiments(self):
        stats = verify.check_studies()
        self.assertEqual(stats["synthetic_trials"], 232)
        self.assertEqual(stats["starts"]["sweep"]["total"], 232*2*12)
        self.assertEqual(stats["starts"]["fixtures"]["total"], 3*2*4*12)
        for n in stats["metric_rows"].values():
            self.assertGreater(n, 0)

    def test_missing_extra_and_changed(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            base = root/"check"
            generated = root/"generated"
            base.mkdir()
            generated.mkdir()
            page = root/"page.html"
            page.write_bytes(b"placeholder")
            with patch.object(replay, "DATA", base), patch.object(replay, "OUTPUT", page):
                with self.assertRaises(Unavailable):
                    replay.receipt(generated, page)
                for name in replay.PRIMARY | replay.ADDITIONAL:
                    (base/name).write_bytes(name.encode())
                    (generated/name).write_bytes(name.encode())
                self.assertTrue(replay.receipt(generated, page)["complete"])
                (generated/"fixtures.json").write_bytes(b"changed")
                receipt = replay.receipt(generated, page)
                self.assertFalse(receipt["complete"])
                self.assertEqual(set(receipt["mismatched"]), {"fixtures.json"})
                (generated/"other").touch()
                with self.assertRaises(Unavailable):
                    replay.receipt(generated, page)

    def test_reject_bad_manifest_before_file_access(self):
        valid = "0"*64+"  reports/codex/r5a/example.json\n"
        for data in ("bad", valid+valid, valid.replace("example", "../escape"),
                     valid.replace("reports/codex/r5a", "elsewhere")):
            with self.assertRaisesRegex(Unavailable, "duplicate"):
                verify.verify_list(data.encode())
