import math
import unittest

from hh.source_flags import (SIDE_PAIRS, MIDLINE, WARNINGS, DUPLICATES, assess_pairs,
                             label_atlas, object_label, source_props, verify_exceptions)
from tools.audit_source import check_labels


class SourceWarnings(unittest.TestCase):
    def setUp(self):
        self.objects = {}
        self.boxes = {}
        for pairs in (SIDE_PAIRS, MIDLINE):
            for (left,right), (name, _) in pairs.items():
                for fj, side in [(left,"left"), (right,"right")]:
                    self.objects[fj] = {"fj":fj, "name":side+" "+name, "primary":"FMA1"}
                self.boxes[left] = [-15.,-3.] if pairs is SIDE_PAIRS else [-4.,3.]
                self.boxes[right] = [2.,15.] if pairs is SIDE_PAIRS else [-2.,4.]
        for pair in DUPLICATES:
            for fj in pair:
                self.objects[fj] = {"fj":fj,"name":"same","primary":"FMA2"}
        self.objects["FJ3553"] = {"fj":"FJ3553","name":"posterior cecal artery","primary":"FMA14817"}
        self.items = list(self.objects.values())

    def test_conflicts_are_quarantined_without_relabeling(self):
        official = [i["name"] for i in self.items]
        flags = label_atlas(self.items)
        self.assertEqual(len(flags), 21)
        self.assertEqual(official, [i["name"] for i in self.items])
        for i in self.items:
            k=flags[i["fj"]]["kind"]
            self.assertIn(WARNINGS[k][1],object_label(i))
            self.assertIn(WARNINGS[k][0],i["zh"])
            self.assertEqual(source_props(i)["hh_use_for_quantitation"],"excluded")
        self.assertEqual(source_props({"fj":"FJ3147"}), {})

    def test_recheck_catches_an_extra_exchange(self):
        pairs = assess_pairs(self.items,self.boxes)
        verify_exceptions(pairs)
        extra = dict(pairs[0],concept="unknown pair",result="laterality_conflict")
        for incompatible in [pairs+[extra], pairs[:-1]]:
            with self.assertRaisesRegex(ValueError,"discrepancy"):
                verify_exceptions(incompatible)

    def test_no_silent_flip_or_uncertain_bounds(self):
        self.objects["FJ1469"]["name"]="right flexor pollicis brevis"
        with self.assertRaises(ValueError):
            label_atlas(self.items)
        with self.assertRaises(ValueError):
            assess_pairs(self.items,dict(self.boxes,FJ1736=[math.nan,1.]))

    def test_missing_csv_warning(self):
        flags=label_atlas(self.items)
        atlas={"items":self.items,"audit":{"source_exceptions":flags}}
        rows=[{"FJ":i["fj"],"English":i["name"],"FMA":i["primary"],"中文检索词":i["zh"],
               "来源警告":i["source_warning"]["kind"],
               "关联FJ":i["source_warning"]["related_fj"] or ""} for i in self.items]
        self.assertEqual(check_labels(atlas,rows),flags)
        rows[0]["来源警告"]=""
        with self.assertRaises(ValueError):
            check_labels(atlas,rows)
