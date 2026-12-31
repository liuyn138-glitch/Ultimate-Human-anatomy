"""Tests use only synthetic short byte strings. No Blender, network or user files."""
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import tempfile
import unittest
from zipfile import ZipFile

from tools.rebuild_formal import FILES, recover, matching_reports


class RestoreTests(unittest.TestCase):
    def setUp(self):
        self.files = {key: ("fixture " + key).encode() for key in FILES}
        self.lock = {k: {"bytes": len(v), "sha256": sha256(v).hexdigest()}
                     for k, v in self.files.items()}
        self.files["sources.lock.json"] = json.dumps(self.lock).encode()
        self.files["ATTRIBUTION.txt"] = b"fixture"

    def recover(self, out, files):
        stream = BytesIO()
        with ZipFile(stream, "w") as z:
            for name, value in files.items():
                z.writestr(name, value)
        with ZipFile(stream) as z:
            recover(z, out, self.lock)

    def test_restore_only_declared_inputs_without_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp) / "raw"
            self.recover(raw, self.files)
            self.assertEqual({f.name for f in raw.iterdir()}, set(FILES) | {"sources.lock.json"})
            with self.assertRaises(FileExistsError):
                self.recover(raw, self.files)

    def test_missing_extra_moved_and_wrong_inputs_fail(self):
        with tempfile.TemporaryDirectory() as tmp:
            files = self.files.copy()
            name = FILES[0]
            changed = {**files, name: b"x" * len(files[name])}
            files.pop(name)
            for i, bad in enumerate([files, {**self.files, "../extra": b"x"},
                                     {**files, "../" + name: b"x"}, changed,
                                     {**self.files, "sources.lock.json": b"{}"}]):
                with self.assertRaises(ValueError):
                    self.recover(Path(tmp) / str(i), bad)
            self.assertFalse((Path(tmp) / "extra").exists())

    def test_both_scene_hashes_must_match_and_no_other_field_may_drift(self):
        original = dict(blend_sha256="source", count=11, frames_checked=30)
        rebuilt = {**original, "blend_sha256": "new"}
        matching_reports(original, rebuilt, "source", "new")
        for invalid in (original, {**rebuilt, "count": 10}, {**rebuilt, "frames_checked": 29},
                        {**rebuilt, "unexpected": True}):
            with self.assertRaises(ValueError):
                matching_reports(original, invalid, "source", "new")
        with self.assertRaises(ValueError):
            matching_reports(original, rebuilt, "not-source", "new")
