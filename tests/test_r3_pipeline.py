"""The end-to-end command should never replace a missing reference or accept a partial check."""
from hashlib import sha256
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from tools.r3.reproduce import Blocked, retrieve, STAGES
from tools.r3.bootstrap import node_package


class Pipeline(unittest.TestCase):
    def test_cached_inputs_are_verified(self):
        row = dict(name="tiny.txt", url="https://ndownloader.figshare.com/files/1", bytes=2,
                   sha256=sha256(b"ok").hexdigest())
        with tempfile.TemporaryDirectory() as tmp, mock.patch("urllib.request.urlopen") as request:
            path = Path(tmp)
            with self.assertRaises(Blocked):
                retrieve(path, row, False)
            item = path/"tiny.txt"
            item.write_bytes(b"ok")
            self.assertEqual(retrieve(path, row, False), row["sha256"])
            item.write_bytes(b"no")
            with self.assertRaises(Blocked):
                retrieve(path, row, True)
            self.assertEqual(item.read_bytes(), b"no")
            for bad in (dict(url="http://example.com/1"), dict(name="../tiny.txt")):
                with self.assertRaises(Blocked):
                    retrieve(path, row | bad, True)
            request.assert_not_called()

    def test_wrong_node_archive_stops_before_unpack(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            (path/"playwright-1.63.0.tgz").write_bytes(b"not a package")
            with self.assertRaisesRegex(ValueError, "wrong Node archive"):
                node_package("playwright", path, path/"node_modules")
            self.assertFalse((path/"node_modules").exists())

    def test_complete_workflow(self):
        self.assertEqual(STAGES, ("minimal", "tests", "solve", "waves", "timing", "origins",
                                  "independent", "sensors", "sensor_audit", "lab", "browser", "exports"))
