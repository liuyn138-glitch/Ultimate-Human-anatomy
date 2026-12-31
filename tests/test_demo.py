"""Offline rendering must only embed pinned geometry and verified inline scripts."""
import json
from pathlib import Path
import re
import tempfile
import unittest

from tools.offline_demo import assemble, digest


class Demo(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root / "src").mkdir()
        record = {"name": "renal.glb",
                  "sha256": "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"}
        (self.root / "src/provenance.json").write_text(json.dumps({"assets": [record]}))
        self.page = self.root / "index.html"
        self.page.write_text(f"script-src '{digest('sample')}'<body><script>sample</script></body>")

    def test_only_two_pinned_scripts(self):
        html = assemble(self.root, b"abc")
        scripts = re.findall(r"<script>(.*?)</script>", html, re.DOTALL)
        self.assertEqual(len(scripts), 2)
        self.assertIn("atob('YWJj')", scripts[1])
        self.assertIn(f"script-src '{digest(scripts[0])}' '{digest(scripts[1])}'", html)

    def test_rejects_unregistered_model_and_tampered_viewer(self):
        with self.assertRaises(ValueError):
            assemble(self.root, b"wrong")
        self.page.write_text(self.page.read_text().replace("sample", "modified"))
        with self.assertRaises(ValueError):
            assemble(self.root, b"abc")
