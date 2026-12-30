import cmath
import csv
import io
import math
from pathlib import Path
import tempfile
import unittest
import zipfile

from hh.renal import Bed,cycle,simulate,split
from hh.atlas import index, members, read_obj, ELEMENTS, ROI, acquire
from tools.smoke import fixture
from tools.bundle import package
from hh.atlas import write_json, EXPECTED
from healthhub import new_folder


class Hemodynamics(unittest.TestCase):
    def test_parallel(self):
        self.assertEqual(split(2,1,pressure=1),(.5,1))
        self.assertEqual(split(2,1,total=2),(2/3,4/3))
        self.assertAlmostEqual(sum(split(12,10,total=18)),18)

    def test_invalid(self):
        for k in [0,-1,math.nan,math.inf]:
            for p in ["rp","rd","c"]:
                with self.assertRaises(ValueError): Bed(**{p:k})
        with self.assertRaises(ValueError): split(2,1)
        with self.assertRaises(ValueError): split(2,1,total=2,pressure=1)
        with self.assertRaises(ValueError): cycle(Bed(),n=0)

    def test_baseline(self):
        rows,s=cycle(Bed(),amplitude=0)
        for r in rows:
            self.assertAlmostEqual(r["pc_mmHg"],77)
            self.assertAlmostEqual(r["qin_ml_s"],9)
            self.assertAlmostEqual(r["qout_ml_s"],9)

    def test_reference_shift(self):
        a,_=cycle(Bed(),pv=5)
        b,_=cycle(Bed(),pv=16)
        for x,y in zip(a,b):
            self.assertAlmostEqual(x["qin_ml_s"],y["qin_ml_s"])
            self.assertAlmostEqual(y["pc_mmHg"]-x["pc_mmHg"],11)

    def test_periodic_and_volume_balance(self):
        for b in [Bed(),Bed(4),Bed(1.5,12,.08)]:
            r,s=cycle(b)
            self.assertLess(s["max_abs_balance_ml_s"],1e-9)
            self.assertLess(s["periodic_error_mmHg"],1e-9)
            self.assertAlmostEqual(s["mean_in"],s["mean_out"])
            self.assertAlmostEqual(s["mean_in"],90/(b.rp+b.rd))
            self.assertGreater(max(abs(x["storage_ml_s"]) for x in r),1)

    def test_first_order(self):
        for bed in (Bed(),Bed(4)):
            err=[]
            for n in [60,120,240,480]:
                w=math.tau
                H=bed.rd/(bed.rp+bed.rd+1j*w*bed.c*bed.rp*bed.rd)
                rows,_=cycle(bed,n)
                exact=lambda t:5+90*bed.rd/(bed.rp+bed.rd)+(15*H*cmath.exp(1j*w*t)).imag
                err.append(max(abs(row['pc_mmHg']-exact(row['time_s'])) for row in rows))
            self.assertLess(err[2],.08)
            self.assertTrue(all(1.9<a/b<2.1 for a,b in zip(err,err[1:])))

    def test_csv(self):
        with tempfile.TemporaryDirectory() as d:
            data=simulate(Path(d))["cases"]
            self.assertAlmostEqual(data["left_rp_x2"]["L"]["mean_in"],7.5)
            self.assertEqual(data["symmetric"]["R"],data["left_rp_x2"]["R"])
            with open(Path(d)/"renal.csv",newline="") as f:
                rows=list(csv.DictReader(f))
            self.assertEqual(len({(x['case'],x['side'],x['step']) for x in rows}),960)


class Geometry(unittest.TestCase):
    def test_index_coverage_and_fixture_guard(self):
        with tempfile.TemporaryDirectory() as d:
            raw=Path(d)/"raw";fixture(raw)
            with self.assertRaises(ValueError):index(raw)
            x=index(raw,fixture=True)
            self.assertEqual(x['mesh_count'],12)
            self.assertEqual({v['fj'] for v in x['items'] if v['role']},set(ROI))
            self.assertEqual(len({v['role'] for v in x['items'] if v['role']}),8)
            self.assertEqual(x['unmapped'],[])

    def test_release_rejects_fake_or_partial(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            for flag,n in [(True,EXPECTED),(False,EXPECTED-1)]:
                write_json(root/"atlas.json",dict(fixture=flag,mesh_count=n))
                with self.assertRaisesRegex(ValueError,"non-fixture"):
                    package(root,root,root/"release")
                self.assertFalse((root/"release").exists())

    def test_release_rejects_non_synthetic(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            write_json(root/"atlas.json",dict(fixture=False,mesh_count=EXPECTED))
            write_json(root/"summary.json",dict(synthetic=False))
            with self.assertRaisesRegex(ValueError,"synthetic"):
                package(root,root,root/"release")
            self.assertFalse((root/"release").exists())

    def test_missing_piece(self):
        with tempfile.TemporaryDirectory() as d:
            raw=Path(d)/"raw";fixture(raw)
            tab=raw/ELEMENTS
            tab.write_text("".join(line for line in tab.read_text().splitlines(True) if "FJ3478" not in line))
            with self.assertRaisesRegex(ValueError,"FMA14336"):index(raw,fixture=True)

    def test_obj_indices(self):
        v,t=read_obj(io.BytesIO(b'v 0 0 0\nv 1 0 0\nv 0 1 0\nf -3//1 2/3/4 3\n'))
        self.assertEqual(t,[[0,1,2]])
        for face in [b"1 2 0",b"-4 1 2",b"1 1 2",b"1 2 4"]:
            with self.assertRaises(ValueError):
                read_obj(io.BytesIO(b'v 0 0 0\nv 1 0 0\nv 0 1 0\nf '+face))

    def test_bad_archive(self):
        for names in [("../FJ123.obj",),("x/FJ2.obj","y/FJ2.obj"),("unknown.obj",)]:
            with zipfile.ZipFile(io.BytesIO(),"w") as z:
                for k in names:z.writestr(k,"fixture")
                with self.assertRaises(ValueError):members(z)

    def test_preserve_output(self):
        with tempfile.TemporaryDirectory() as t:
            with self.assertRaises(FileNotFoundError):acquire(Path(t),offline=True)
            Path(t,"demo").touch()
            with self.assertRaises(FileExistsError):new_folder(t)

if __name__=="__main__":unittest.main()
