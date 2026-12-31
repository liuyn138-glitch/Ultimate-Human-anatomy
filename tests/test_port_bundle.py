from importlib.util import find_spec
from pathlib import Path
import tempfile
import unittest
from zipfile import ZipFile,ZipInfo


@unittest.skipUnless(find_spec("numpy") and find_spec("PIL"),"packaging needs NumPy and Pillow")
class PortBundle(unittest.TestCase):
    def test_unknown_incomplete_or_symlinked_member(self):
        from tools.bundle_ports import SURFACES,inventory,CONTENTS
        with tempfile.TemporaryDirectory() as d:
            for kind in ("unknown","missing","link","valid"):
                target=Path(d)/kind/SURFACES
                target.parent.mkdir()
                with ZipFile(target,"x") as z:
                    z.writestr("ATTRIBUTION.txt","test")
                    for name in CONTENTS[SURFACES]:
                        if kind=="missing" and name=="ports.json":
                            continue
                        item=ZipInfo(name)
                        if name=="ports.json" and kind=="link":
                            item.create_system=3
                            item.external_attr=0o120777<<16
                        z.writestr(item,"fixture")
                    if kind=="unknown":
                        z.writestr("../escape","bad")
                if kind=="valid":
                    self.assertEqual(len(list(inventory(target))),len(CONTENTS[SURFACES])+1)
                else:
                    with self.assertRaises(ValueError):
                        list(inventory(target))

    def test_reports_and_source_lock_are_lf_normalized(self):
        from tools.bundle_ports import evidence_bytes
        with tempfile.TemporaryDirectory() as d:
            for name,expected in (("a.md",b"one\ntwo\n"),("sources.lock.json",b"one\ntwo\n"),
                                  ("a.csv",b"one\r\ntwo\n"),("ports.json",b"one\r\ntwo\n")):
                f=Path(d)/name
                f.write_bytes(b"one\r\ntwo\n")
                self.assertEqual(evidence_bytes(f),expected)

    def test_untrusted_manifest_does_not_unpack(self):
        from tools.verify_port_download import check_files
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            (p/"SHA256SUMS").write_bytes(b"test")
            with self.assertRaises(ValueError):
                check_files(p,"0"*40,"0"*64,p/"should_not_exist")
            self.assertFalse((p/"should_not_exist").exists())
