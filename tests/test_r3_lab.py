"""Offline data and independent export checks. No live network or browser here."""
import base64
import hashlib
from importlib.util import find_spec
import json
from pathlib import Path
import re
import tempfile
import unittest

if find_spec("numpy") and find_spec("scipy"):
    import numpy as np
    from scipy.integrate import quad
    from hh.pulse.physics import Load, protocol
    from tools.r3 import lab, exports


class PortableArtifact(unittest.TestCase):
    def test_self_contained_receipt(self):
        root = Path(__file__).resolve().parents[1]/"examples/r3"
        src = (root/"HealthHub-Pulse-Wave.html").read_text("utf-8")
        hit = re.search(r'id="data" type="application/json" data-sha256="([a-f0-9]+)">(.*?)</script>', src)
        self.assertIsNotNone(hit)
        self.assertEqual(hashlib.sha256(hit[2].encode()).hexdigest(), hit[1])
        doc = json.loads(hit[2])
        self.assertEqual(doc["config_sha256"], hashlib.sha256((root/"study.json").read_bytes()).hexdigest())
        self.assertEqual(doc["config"], json.loads((root/"study.json").read_text("utf-8")))
        self.assertEqual(len(doc["pulses"]), 3)
        cases = doc["sensors"]["table"]
        self.assertEqual(len({r["key"] for r in cases}), len(cases))
        self.assertEqual(len(cases), 46)
        self.assertEqual(sum(r["trials"] for r in cases), doc["sensors"]["total"])
        self.assertEqual(sum(r["trials"]-r["successful"] for r in cases), doc["sensors"]["failures"])
        self.assertEqual(sum(r["edge_count"] for r in cases), doc["sensors"]["edges"])
        self.assertEqual(doc["sensors"]["plan_sha256"], hashlib.sha256((root/"sensors.json").read_bytes()).hexdigest())
        for obj in doc["pulses"]:
            self.assertEqual(obj["field"]["shape"], [401, 81, 3])
            for arr in (obj["field"], obj["aux"]):
                self.assertEqual(hashlib.sha256(base64.b64decode(arr["data"], validate=True)).hexdigest(),
                                 arr["sha256"])


@unittest.skipUnless(find_spec("numpy") and find_spec("scipy"), "requires NumPy and SciPy")
class Data(unittest.TestCase):
    def test_sensor_design_and_missing_rows(self):
        page = (lab.CONFIG.parent/lab.PAGE).read_text("utf-8")
        doc = json.loads(re.search(r'id="data" type="application/json"[^>]*>(.*?)</script>', page)[1])
        design = doc["design"]
        self.assertEqual(len(design["rows"]), 36)
        lab.check_design(design, protocol())
        for key, value in (("rank", 0), ("delay_sd_ms", 0.), ("unknown_speed", True),
                           ("layout", "unsupported"), ("precision", not design["rows"][0]["precision"])):
            bad = [design["rows"][0] | {key: value}] + design["rows"][1:]
            with self.subTest(field=key), self.assertRaisesRegex(ValueError, "design"):
                lab.check_design(dict(design, rows=bad), protocol())
        with self.assertRaisesRegex(ValueError, "incomplete design"):
            lab.check_design(dict(design, rows=design["rows"][1:]+[design["rows"][1]]), protocol())

    def test_file_only(self):
        lab.FileOnly().feed('<svg><use href="#go"/></svg><script>const src=0</script>')
        for src in ('<img src="x.png">', '<script src="//external">', '<use href="bad#fragment">',
                    '<video poster="http://example.org">', '<object data="file:local">'):
            with self.subTest(tag=src), self.assertRaises(ValueError):
                lab.FileOnly().feed(src)

    def test_portable_arrays(self):
        v = np.arange(36, dtype=">f8").reshape(6, 6)[1::2, ::-1]
        a = lab.pack(v)
        encoded = base64.b64decode(a["data"])
        self.assertTrue(np.array_equal(np.frombuffer(encoded, "<f8").reshape(a["shape"]), v))
        self.assertEqual(hashlib.sha256(encoded).hexdigest(), a["sha256"])
        for bad in ([np.nan], [np.inf], []):
            with self.assertRaises(ValueError):
                lab.pack(bad)

    def test_exact_gaussian_zero_dimensional(self):
        cfg = protocol()["lab"]
        t = np.array([0., .002, .008, .009, .013, .04, .05])
        load = Load.lab_units(4, 8, .12, 95)
        p, q, pc = lab.lumped(t, load, cfg)
        for i, s in enumerate(t):
            def integrand(u):
                x = (u-cfg["gaussian_peak_s"])/cfg["gaussian_width_s"]
                return 1e-6*cfg["gaussian_peak_ml_s"]*np.exp(-x*x-(s-u)/(load.cap*load.rd))/load.cap
            self.assertAlmostEqual(pc[i]-load.pv, quad(integrand, 0, s)[0], places=9)
            self.assertAlmostEqual(p[i]-pc[i], load.rp*q[i], places=9)

    def test_partial_evidence_and_bad_export_rejected(self):
        with self.assertRaisesRegex(ValueError, "coverage"):
            exports.check_browser(dict(schema="healthhub.pulse.offline.v1", tests=["ok"]*12, layouts=[]))
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)/"sample.csv"
            for data in ("", "# schema=v\n# schema=v\nx\n1\n", "x,x\n0,1\n"):
                out.write_text(data, encoding="utf-8")
                with self.assertRaises(ValueError):
                    exports.exported(out)
        with self.assertRaisesRegex(ValueError, "missing data"):
            exports.error(np.ones(2), np.array([1., np.nan]), 1e-8, "mask")
        with self.assertRaisesRegex(ValueError, "max abs"):
            exports.error(np.ones(2), np.array([1., 1e6]), 1e-8, "units")
