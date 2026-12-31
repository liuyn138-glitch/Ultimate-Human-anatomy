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
