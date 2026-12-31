"""No browser or scientific dependency needed for the bundle and privacy checks."""
from base64 import b64encode
from hashlib import sha256
from html.parser import HTMLParser
from pathlib import Path
import unittest

from hh.r5a import CHANNELS, CONFIG_HASH, ROOT, strict_load
from tools.r5a.exchange import read_csv
from tools.r5a.lab import DATA, OUTPUT, payload, render


class Inspection(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = set()
        self.scripts = []
        self.active = False
        self.policy = ""

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if "id" in a:
            if a["id"] in self.ids:
                raise ValueError(a["id"])
            self.ids.add(a["id"])
        if tag == "meta" and "http-equiv" in a:
            self.policy = a["content"]
        if tag == "script":
            self.scripts.append("")
            self.active = True
        for k in ("src", "href", "action", "srcset"):
            if k in a and a[k] not in ("#main", "data:,"):
                raise ValueError("external resource")
        if any(k.startswith("on") for k in a):
            raise ValueError("inline handler")

    def handle_endtag(self, tag):
        if tag == "script":
            self.active = False

    def handle_data(self, data):
        if self.active:
            self.scripts[-1] += data


class Lab(unittest.TestCase):
    def test_rebuild_outside_scientific_stack(self):
        self.assertEqual(OUTPUT.read_bytes(), render())

    def test_closed_page_and_script_integrity(self):
        view = Inspection()
        view.feed(OUTPUT.read_text(encoding="utf8"))
        self.assertEqual(len(view.scripts), 2)
        self.assertIn("connect-src 'none'", view.policy)
        self.assertIn("default-src 'none'", view.policy)
        data, js = view.scripts
        sig = b64encode(sha256(js.encode()).digest()).decode()
        self.assertIn("sha256-"+sig, view.policy)
        self.assertEqual(strict_load(data)["sha"], CONFIG_HASH)
        self.assertTrue({"scope", "contrast", "record", "method", "download"} <= view.ids)
        self.assertNotIn("fetch(", js)
        self.assertNotIn("XMLHttpRequest", js)

    def test_only_synthetic_series(self):
        data = payload()
        self.assertEqual(set(data["cases"]), {"low", "high", "independent"})
        for c in data["cases"].values():
            self.assertEqual(len(c["P"]), 200)
            self.assertEqual(c["train"], 100)
            for ch in CHANNELS:
                self.assertEqual(len(c["Q"][ch]), 200)

        def safe(obj):
            if type(obj) == dict:
                self.assertFalse({"P", "Q", "H", "edges", "samples", "predictions", "parameters",
                                  "intervals", "timestamps", "spectra", "template_coefficients"} & obj.keys())
                for v in obj.values():
                    safe(v)
            if type(obj) == list:
                self.assertLessEqual(len(obj), 10)
                for v in obj:
                    safe(v)

        safe(data["development"])

    def test_study_hashes_and_csv(self):
        for kind in ("synthetic", "development"):
            index = strict_load((DATA/(kind+"-index.json")).read_bytes())
            self.assertEqual(index["config_sha256"], CONFIG_HASH)
            for name, info in index["files"].items():
                self.assertEqual(name, Path(name).name)
                content = (DATA/name).read_bytes()
                self.assertEqual(info["bytes"], len(content))
                self.assertEqual(info["sha256"], sha256(content).hexdigest())
            raw = strict_load((DATA/(kind+"-metrics.json")).read_bytes())
            self.assertEqual(len(raw), index["metric_rows"])
            self.assertEqual(raw, read_csv((DATA/(kind+"-metrics.csv")).read_bytes()))

    def test_policy_does_not_replace_original_config(self):
        state = strict_load((ROOT/"examples/r5a/access.json").read_bytes())
        self.assertFalse(state["protocol_changed"])
        self.assertTrue(all(state[which+"_"+action] is False
                            for which in ("development", "confirmation") for action in ("read", "fetch")))
