import tempfile
import unittest
from pathlib import Path

from tools.privacy import scan
from hh.atlas import sha
from tools.receipt import verify


class PublicEvidence(unittest.TestCase):
    def test_chunked_redaction(self):
        self.assertEqual(scan([b"FJ123", b"\x00\x01"]), 7)
        for chunks in ([b"C:\\Use", b"rs\\example\\Documents"],
                       [b"/home/ex", b"ample/project"], [b"AppData\\x"], []):
            with self.assertRaises(ValueError):
                scan(chunks)

    def test_empty_and_altered_receipts(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)
            with self.assertRaises(ValueError):
                verify(path)
            file = path/"example.json"
            file.write_bytes(b"{}")
            sums = path/"SHA256SUMS"
            sums.write_text(sha(file)+"  "+file.name+"\n")
            self.assertEqual(verify(path)[file.name], sha(file))
            file.write_bytes(b"[]")
            with self.assertRaises(ValueError):
                verify(path)

    def test_unlisted_duplicate_and_escape(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)
            (path/"one").touch()
            line = sha(path/"one")+"  one\n"
            for body in ("", line+line, line.replace("one","../one"), line.replace("one","two")):
                (path/"SHA256SUMS").write_text(body)
                with self.assertRaises(ValueError):
                    verify(path)
