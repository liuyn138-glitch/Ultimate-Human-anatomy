import copy
from pathlib import Path
import tempfile
import unittest

from tools.compare_release import compare_audits, compare_metadata, same_scene_report
from hh.source_flags import source_props, object_label
from hh.atlas import sha


class ReleaseComparison(unittest.TestCase):
    def test_wrong_scene_report(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "body.blend"
            path.write_bytes(b"test doubles only")
            r = dict(scene="body.blend", scope="body", sha256=sha(path), objects=2234, frames=0,
                     fixture=False, problems=[], blender="5.3.1", verdict="PASS")
            same_scene_report(r, path, "body")
            for delta in ({"scene":"renal.blend"}, {"scope":"renal"}, {"sha256":"0"*64},
                          {"objects":11}, {"verdict":"FAIL"}, {"problems":["error"]}, {"fixture":True}):
                with self.assertRaises(ValueError):
                    same_scene_report(dict(r, **delta), path, "body")

    def test_metadata_only(self):
        fj = "FJ1469"
        item = dict(fj=fj, zh="【侧别冲突】源标左侧拇短屈肌", name="left flexor pollicis brevis",
                    source_warning={"kind":"laterality_conflict", "related_fj":"FJ1469M"})
        old = {"nodes":[dict(extras={"hh_fj":fj, "hh_zh":"", "hh_name":item["name"]}, mesh=0)]}
        new = copy.deepcopy(old)
        node = new["nodes"][0]
        node.update(name=object_label(item))
        node["extras"].update(hh_zh=item["zh"], **source_props(item))
        compare_metadata((old, "same"), (new, "same"), {fj:item})
        with self.assertRaises(ValueError):
            compare_metadata((old,"same"), (new,"different"), {fj:item})
        for delta in [{"matrix":[1]}, {"mesh":3}, {"extras":old["nodes"][0]["extras"]}]:
            with self.assertRaises(ValueError):
                compare_metadata((old,"same"), ({"nodes":[dict(node,**delta)]},"same"), {fj:item})

    def test_cannot_hide_or_replace_failure(self):
        record = {"code":"G_PAIRS", "scope":"names", "status":"FAIL", "observed":["a", "b"]}
        cloud = {"scope":"body", "verdict":"FAIL", "checks":[record], "counts":{"FAIL":1}}
        compare_audits(cloud, cloud, "body", Path("."))
        for d in [dict(observed=["c"]), dict(status="PASS"), dict(code="unrelated")]:
            with self.assertRaises(ValueError):
                compare_audits(cloud, dict(cloud, checks=[dict(record, **d)]), "body", Path("."))

    def test_frozen_cloud_suite(self):
        from tools.compare_release import read, CLOUD, check_suite
        obj = read(CLOUD/"reproduction.json")
        check_suite(obj, "cloud-rc", complete=True)
        with self.assertRaises(ValueError):
            check_suite(obj, "pr6")

    def test_r2_browser_evidence_preserves_coverage(self):
        from tools.compare_release import ROOT, read, check_r2_browser
        for name in ("r2-browser.json", "merged-browser.json"):
            report = read(ROOT/"reports/codex/r2"/name)
            check_r2_browser(report)
            report["results"].reverse()
            check_r2_browser(report)

    def test_r2_browser_rejects_forged_total_and_case_substitution(self):
        from tools.compare_release import ROOT, read, check_r2_browser
        report = read(ROOT/"reports/codex/r2/merged-browser.json")
        cases = report["results"]
        for delta in (dict(failed=1), dict(passed=29), dict(metrics=dict(assetTriangles=4)),
                      dict(results=cases[:-1]), dict(results=cases[:-1]+[cases[0]]),
                      dict(results=cases[:-1]+[dict(cases[-1], name="unreviewed")]),
                      dict(results=cases[:-1]+[dict(cases[-1], status="FAIL")])):
            with self.subTest(fields=list(delta)), self.assertRaises(ValueError):
                check_r2_browser(dict(report, **delta))

    def test_suite_modules_cannot_compensate_for_omissions(self):
        from tools.compare_release import read, CLOUD, check_suite
        r = read(CLOUD/"reproduction.json")
        r["stages"]["r1"] = dict(status="PASS",exit=0)
        r["stages"]["unit/test_regulation"] = dict(status="PASS",exit=0,tests=16,skipped=0)
        r["unit_tests"] = 111
        check_suite(r,"v0.1.0")
        with self.assertRaises(ValueError):
            check_suite(r,"pr6")
        r["stages"]["unit/test_regulation"]["tests"] = 20
        r["stages"]["unit/test_self_intersection"] = dict(status="PASS",exit=0,tests=4,skipped=0)
        r["unit_tests"] = 119
        check_suite(r,"pr6",complete=True)
        for change in [dict(tests=3),dict(skipped=1),dict(status="FAIL"),dict(exit=1)]:
            modified = copy.deepcopy(r)
            modified["stages"]["unit/test_self_intersection"].update(change)
            with self.assertRaises(ValueError):
                check_suite(modified,"pr6")
        r["stages"].pop("svzerod")
        with self.assertRaises(ValueError):
            check_suite(r,"pr6")
        r["not_run"] = {"svzerod":"not installed"}
        check_suite(r,"pr6")
        with self.assertRaises(ValueError):
            check_suite(r,"pr6",complete=True)
        r["stages"]["unit/test_regulation"]["tests"] += 1
        r["stages"]["unit/test_self_intersection"]["tests"] -= 1
        with self.assertRaises(ValueError):
            check_suite(r,"pr6")

    def test_receipt_rejects_replacement_of_both_asset_and_manifest(self):
        from tools.check_download import check_download
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            asset=root/"asset"
            def update(value):
                asset.write_bytes(value)
                (root/"SHA256SUMS").write_bytes((sha(asset)+"  asset\n").encode("ascii"))
            update(b"baseline")
            files={p.name:dict(sha256=sha(p),bytes=p.stat().st_size,draft_matches=True,public_matches=True)
                   for p in root.iterdir()}
            record=dict(files=files,total_bytes=sum(v["bytes"] for v in files.values()))
            self.assertEqual(check_download(root,record),(2,record["total_bytes"]))
            with self.assertRaises(ValueError):
                check_download(root,dict(record,total_bytes=0))
            update(b"modified")
            with self.assertRaises(ValueError):
                check_download(root,record)
