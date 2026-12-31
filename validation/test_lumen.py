"""Tests of the lumen measurement on synthetic volumes; no patient data is needed."""

import hashlib
import importlib.util
import json
import math
import re
import tempfile
import unittest
import zlib
from pathlib import Path
from xml.etree import ElementTree

HAVE = importlib.util.find_spec("numpy") is not None and importlib.util.find_spec("scipy") is not None
if HAVE:
    import numpy as np
    from scipy import ndimage

    import ct_fetch
    import lumen
    import lumen_review as review
    import lumen_study as study


def body(noise: float = 15.0) -> tuple:
    """A vertical aorta of radius 9 mm and a curved branch of radius 2.6 mm in fat, blurred like a scan."""
    spacing = np.array([1.0, 0.7, 0.7])
    shape = (60, 90, 110)
    z, y, x = np.meshgrid(*[np.arange(n) * h for n, h in zip(shape, spacing)], indexing="ij")
    aorta = np.hypot(y - 30, x - 20)
    s = np.linspace(0, 1, 400)
    course = np.stack([30 - 8 * np.sin(s * 2.2), 30 + 14 * s ** 2, 20 + 45 * s], axis=1)
    from scipy.spatial import cKDTree
    branch = cKDTree(course).query(np.stack([z, y, x], axis=-1).reshape(-1, 3))[0].reshape(shape)
    outer = (aorta < 10) | (branch < 3.6)
    inner = (aorta < 9) | (branch < 2.6)
    image = np.where(inner, 300.0, np.where(outer, lumen.WALL_HU, -100.0))
    image = ndimage.gaussian_filter(image, 0.9 / spacing)
    grain = ndimage.gaussian_filter(np.random.default_rng(3).normal(size=shape), (0.4, 0.8, 0.8))
    return lumen.Volume((image + noise * grain / grain.std()).astype(np.float32), spacing), course


@unittest.skipUnless(HAVE, "NumPy and SciPy not installed")
class Sections(unittest.TestCase):
    def test_blurred_ellipse_against_brute_force(self):
        fine = 0.05
        g = np.arange(-9, 9 + fine / 2, fine)
        u, w = np.meshgrid(g, g, indexing="ij")
        for a, b, angle in ((2.5, 2.5, 0.0), (1.2, 1.2, 0.0), (3.0, 2.4, 0.6)):
            c, s = math.cos(angle), math.sin(angle)
            solid = (((c * u + s * w) / a) ** 2 + ((-s * u + c * w) / b) ** 2 < 1).astype(float)
            brute = ndimage.gaussian_filter(solid, np.array([0.7, 1.0]) / fine)
            model = lumen.blurred(u, w, a, b, angle, np.diag([0.49, 1.0]))
            self.assertLess(np.abs(model - brute).max(), 0.035)
            self.assertAlmostEqual(model.sum() / brute.sum(), 1, delta=0.02)

    def test_known_tubes_are_recovered(self):
        for blood, radius in ((300, 1.5), (300, 3.0), (180, 2.5), (120, 2.5)):
            with self.subTest(blood=blood, radius=radius):
                row = study.phantom((blood, radius))
                self.assertEqual(row["accepted"], 12)
                self.assertLess(abs(row["bias_mm"][0]), 0.06)
                self.assertGreater(row["bias_mm"][1], 0.1)    # half height: too wide
                self.assertLess(row["bias_mm"][2], -0.1)      # fixed level: too narrow

    def test_section_without_vessel_is_refused(self):
        flat = np.random.default_rng(0).normal(-100, 15, lumen.U.shape)
        self.assertFalse(lumen.fit(flat, 300, np.eye(2) * 0.8, noise=15).ok)


@unittest.skipUnless(HAVE, "NumPy and SciPy not installed")
class Vessel(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.volume, cls.course = body()
        # The scan was blurred by 0.9 mm; linear interpolation of the voxels adds h^2/6.
        cls.blur = lumen.Blur(math.hypot(0.9, 0.7 / math.sqrt(6)), math.hypot(0.9, 1 / math.sqrt(6)))
        cls.main = study.trace(cls.volume, cls.blur, cls.course[-60], np.array([30.0, 30.0, 20.0]))

    def test_radius_length_and_course(self):
        rows = self.main["rows"][self.main["first"]:self.main["last"]]
        r = np.array([row["fit"] for row in rows])
        self.assertTrue(all(row["ok"] for row in rows))
        self.assertAlmostEqual(r.mean(), 2.6, delta=0.05)
        self.assertLess(r.std(), 0.08)
        away = [np.linalg.norm(self.course - row["position"], axis=1).min() for row in rows]
        self.assertLess(max(away), 0.35)
        # From the wall of the aorta at x = 29 to the seed, less the trimmed ends.
        inside = self.course[(np.hypot(self.course[:, 1] - 30, self.course[:, 2] - 20) > 9) & (np.arange(400) < 340)]
        length = np.linalg.norm(np.diff(inside, axis=0), axis=1).sum()
        self.assertAlmostEqual(len(rows), length - 5, delta=4)

    def test_second_measurement_from_a_known_course(self):
        line = np.array([row["position"] for row in self.main["rows"]])[self.main["first"]:]
        again = study.trace(self.volume, self.blur, line[-1], np.array([30.0, 30.0, 20.0]), line + 0.4)
        pairs = study.matched(self.main, again)
        self.assertGreater(len(pairs), 15)
        self.assertLess(np.abs(pairs[:, 4] - pairs[:, 1]).max(), 0.15)

    def test_weak_contrast_and_missing_lumen_are_refused(self):
        faint = lumen.Volume((self.volume.data * 0.2).astype(np.float32), self.volume.spacing)
        with self.assertRaises(lumen.LumenError):
            study.trace(faint, self.blur, self.course[-60], np.array([30.0, 30.0, 20.0]))
        with self.assertRaises(lumen.LumenError):
            lumen.cheapest_path(self.volume, np.array([30.0, 5.0, 60.0]), np.array([30.0, 30.0, 20.0]), 300)

    def test_shift_between_two_scans(self):
        moved = lumen.Volume(np.roll(self.volume.data, (3, 5), (0, 2)), self.volume.spacing)
        shift, score = study.shift_between(self.volume, moved, np.zeros(3), np.zeros(3), np.array([20.0, 20, 25]), np.array([40.0, 45, 55]), reach=8.4)
        self.assertLess(np.abs(shift - [3, 0, 3.5]).max(), 0.7)
        self.assertGreater(score, 0.9)

    def test_blur_from_the_skin(self):
        spacing = np.array([2.0, 0.8, 0.8])
        z, y, x = np.meshgrid(*[np.arange(n) * h for n, h in zip((60, 200, 250), spacing)], indexing="ij")
        solid = np.where(((y - 90) / 60) ** 2 + ((x - 100) / 90) ** 2 < 1, 0.0, -1000.0)
        for width in (0.8, 1.2):
            v = lumen.Volume(ndimage.gaussian_filter(solid, [0, width / 0.8, width / 0.8]).astype(np.float32), spacing)
            self.assertAlmostEqual(study.plane_blur(v, 60.0), width, delta=0.12)
        with self.assertRaises(lumen.LumenError):
            study.plane_blur(lumen.Volume(np.full((60, 200, 250), -1000, np.int16), spacing), 60.0)

    def test_review_page_is_offline_and_unanswered(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            np.save(folder / "T_arterial.npy", self.volume.data.astype(np.int16))
            (folder / "T_arterial.json").write_text(json.dumps({"spacing_zyx_mm": self.volume.spacing.tolist()}))
            manifest = {"cases": [{"patient": "T", "collection": "test", "license": "CC0", "doi": "none", "arterial": {"series_uid": "1.2"}}]}
            page = review.build(folder, [{"case": "T", "vessels": [{"vessel": "left", "main": self.main}]}], manifest, "abc")
        self.assertEqual(page.count('type="radio"'), 18)
        self.assertNotRegex(page, r'type="radio"[^>]*checked')
        self.assertNotRegex(page, r'(src|href)="https?:')
        self.assertNotIn("fetch(", page)
        self.assertIn("input:'abc'", page)

    def test_png_holds_the_pixels(self):
        import base64
        image = np.arange(12, dtype=np.uint8).reshape(3, 4)
        raw = base64.b64decode(review.png(image).split(",")[1])
        at = raw.index(b"IDAT")
        rows = zlib.decompress(raw[at + 4:at + 4 + int.from_bytes(raw[at - 4:at], "big")])
        self.assertEqual(rows, b"".join(b"\0" + bytes(r) for r in image))


@unittest.skipUnless(HAVE, "NumPy and SciPy not installed")
class Data(unittest.TestCase):
    def test_manifest(self):
        cases = study.MANIFEST["cases"]
        self.assertEqual(len(cases), 14)
        for c in cases:
            self.assertRegex(c["license"], r"^CC BY [34]\.0$")
            self.assertNotEqual("vessels" in c, "excluded" in c)
            for phase in ("arterial", "later"):
                self.assertLessEqual(c[phase]["thickness_mm"], 2)
                self.assertRegex(c[phase]["prefix"], r"^[0-9a-f-]{36}/$")
                self.assertRegex(c[phase]["series_uid"], r"^[0-9.]+$")
        self.assertEqual(sum(len(c.get("vessels", {})) for c in cases), 24)

    def test_listing_follows_pages_and_checks_digests(self):
        page = '<ListBucketResult xmlns="http://s3.amazonaws.com/doc/2006-03-01/"><Contents><Key>{}</Key><ETag>"{}"</ETag></Contents>{}</ListBucketResult>'
        good = hashlib.md5(b"x").hexdigest()
        answers = iter([page.format("a", good, "<NextContinuationToken>t</NextContinuationToken>").encode(), page.format("b", good, "").encode(), b"not x"])
        original, ct_fetch.get = ct_fetch.get, lambda url: next(answers)
        try:
            items = ct_fetch.listing("p/")
            self.assertEqual(items, [("a", good), ("b", good)])
            if importlib.util.find_spec("pydicom"):
                with self.assertRaisesRegex(ValueError, "checksum"):
                    ct_fetch.image(items[0])
        finally:
            ct_fetch.get = original

    def test_figure_is_valid_xml(self):
        size, change = {"sd_mm": 0.04}, dict.fromkeys(("blur -20 %", "blur +20 %", "wall 0.5 mm", "wall 1.5 mm", "wall 20 HU", "wall 60 HU"), {"mean_mm": 0.05})
        table = [{"blood_hu": 300, "radius_mm": r, "bias_mm": [0.0, 0.3, math.nan if r == 1 else -0.3], "sd_mm": [0.03, 0.05, 0.05]} for r in (1, 2, 4)]
        rows = [{"id": "R4-1", "table": table}, {"id": "R4-3", "difference": size}, {"id": "R4-4", "fit": size}, {"id": "R4-5", "mean_radius_difference": size}, {"id": "R4-7", "change": change}]
        text = study.figure(rows)
        self.assertTrue(ElementTree.fromstring(text).tag.endswith("svg"))
        self.assertNotIn("nan", text)

    def test_missing_volumes_block_the_study(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(study.main(["--ct", folder, "--out", folder + "/out"]), 3)
            self.assertFalse(Path(folder, "out").exists())


if __name__ == "__main__":
    unittest.main()
