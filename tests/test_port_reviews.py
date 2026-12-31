import json
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest
from importlib.util import find_spec


@unittest.skipUnless(find_spec("numpy"),"port schema needs NumPy")
class ReaderComparison(unittest.TestCase):
    def setUp(self):
        from tools.compare_port_reviews import KEYS,LABELS,sha
        self.digest=sha(LABELS)
        self.form=dict(schema="healthhub.port-review.v1",ports_sha256=self.digest,frame="BP3D-mm",scale=.85,
                       choices=[dict(port_id=k,decision="pending",reason="none",mode="shift_mm",value=0) for k in KEYS])

    def test_pending_not_counted_and_identical_not_independent(self):
        from tools.compare_port_reviews import compare
        rows=self.form["choices"]
        r=compare(rows,deepcopy(rows))
        self.assertTrue(r["same_contents"])
        self.assertEqual(r["jointly_recorded"],0)
        self.assertIsNone(r["observed_agreement"])
        self.assertIsNone(r["unweighted_kappa"])
        for item in rows:
            item["decision"]="retain"
        r=compare(rows,deepcopy(rows))
        self.assertEqual(r["matching"],8)
        self.assertIsNone(r["unweighted_kappa"])

    def test_kappa_and_missing(self):
        from tools.compare_port_reviews import compare
        a=self.form["choices"]
        b=deepcopy(a)
        for i,x in enumerate(["retain","retain","revise","revise","unknown"]):
            a[i]["decision"]=x
        for i,x in enumerate(["retain","revise","revise","revise"]):
            b[i]["decision"]=x
        b[1].update(mode="tilt_u_deg",value=-10)
        r=compare(a,b)
        self.assertEqual((r["jointly_recorded"],r["missing"],r["matching"]),(4,4,3))
        self.assertAlmostEqual(r["unweighted_kappa"],.5)
        self.assertEqual(r["observed_agreement"],.75)
        self.assertTrue(r["ports"][1]["needs_resolution"])
        self.assertFalse(r["ports"][1]["same_trial"])

    def test_canonical_form_and_batch(self):
        from tools.compare_port_reviews import sheet
        s=self.form
        s["choices"][0].update(decision="revise",reason="clearance",value=-.5)
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"form.json"
            def write(obj):
                p.write_text(json.dumps(obj,indent=2)+"\n",encoding="utf-8")
            write(s)
            self.assertEqual(sheet(p,self.digest),s["choices"])
            with self.assertRaises(ValueError):
                sheet(p,"0"*64)
            for key,value in (("value",True),("value",.75),("decision","accept"),
                              ("reason","other"),("mode","offset"),("port_id","LRA_IN")):
                bad=deepcopy(s)
                bad["choices"][0][key]=value
                write(bad)
                with self.assertRaises(ValueError):
                    sheet(p,self.digest)
            for k in ("name","note","patient_id"):
                write(dict(s,**{k:""}))
                with self.assertRaises(ValueError):
                    sheet(p,self.digest)

    def test_resolution_flagged_even_on_matching_choice(self):
        from tools.compare_port_reviews import compare
        a=self.form["choices"]
        a[0].update(decision="retain",reason="area")
        r=compare(a,deepcopy(a))
        self.assertTrue(r["ports"][0]["needs_resolution"])
        self.assertTrue(r["same_contents"])
