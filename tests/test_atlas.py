import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from hh.atlas import (ARCHIVE, ELEMENTS, PARTS, acquire, index, members, read_obj,
                      sha)
from tools.smoke import fixture


class SourceContract(unittest.TestCase):
    def test_full_suffix_is_identity(self):
        with zipfile.ZipFile(io.BytesIO(), "w") as z:
            for name in ("FJ1383", "FJ1383M"):
                z.writestr("atlas/"+name+".obj", "v 0 0 0")
            self.assertEqual(set(members(z)), {"FJ1383", "FJ1383M"})
        for bad in ("FJ2M_extra", "FJ2R", "FJ2MM", "FJ2m"):
            with zipfile.ZipFile(io.BytesIO(), "w") as z:
                z.writestr(bad+".obj", "mesh")
                with self.assertRaises(ValueError):
                    members(z)

    def test_missing_faces_and_nonfinite(self):
        for obj in (b"v 0 0 0\n", b"v inf 1 2\n", b"v nan 0 0\n", b"f 1 2 3\n"):
            with self.assertRaises(ValueError):
                read_obj(io.BytesIO(obj))

    def test_wrong_side_in_map_and_duplicate_alias(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)/"raw"
            fixture(root)
            path = root/ELEMENTS
            s = path.read_text()
            for new in [s.replace("FJ3145", "X").replace("FJ3147", "FJ3145").replace("X", "FJ3147"),
                        s+s.splitlines()[1]+"\n"]:
                path.write_text(new)
                with self.assertRaises(ValueError):
                    index(root, fixture=True)

    def test_cache_lock_blocks_changed_bytes(self):
        with tempfile.TemporaryDirectory() as directory, patch("hh.atlas.FILES", [PARTS]):
            root = Path(directory)
            p = root/PARTS
            p.write_text("concept id\trepresentation id\ten\n" +
                         "".join(f"FMA{i}\tBP{i}\tlabel\n" for i in range(101)))
            acquire(root, offline=True)
            old = sha(p)
            p.write_text(p.read_text().replace("label", "changed"))
            with self.assertRaisesRegex(ValueError, "cached bytes"):
                acquire(root, offline=True)
            self.assertEqual(json.loads((root/"sources.lock.json").read_text())[PARTS]["sha256"], old)

    def test_liver_segments_are_not_veins(self):
        import re
        from hh.systems import ROOTS, FALLBACK
        self.assertIn(15737, ROOTS["Viscera"])
        self.assertIsNone(re.search(FALLBACK["Venous"], "hepatovenous segment vi"))
        self.assertIsNotNone(re.search(FALLBACK["Venous"], "dorsal venous network of left hand"))

    def test_missing_archive(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(FileNotFoundError, ARCHIVE):
                acquire(Path(directory), offline=True)
