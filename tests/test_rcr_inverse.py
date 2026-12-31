import copy
import csv
from pathlib import Path
import tempfile
import unittest

try:
    import numpy as np
except ImportError:
    np=None


class Profiles(unittest.TestCase):
    def test_r2_cannot_replace_the_r2_experiment_or_skip_a_unit_test(self):
        from tools.compare_release import read,check_suite,HOME
        original=read(HOME/"pr6-suite.json")
        with self.assertRaises(ValueError):
            check_suite(original,"r2",complete=True)
        x=copy.deepcopy(original)
        x["stages"]["unit/test_bayes"]=dict(status="PASS",tests=13,skipped=0,exit=0)
        x["unit_tests"]=132
        with self.assertRaises(ValueError):
            check_suite(x,"r2",complete=True)
        x["stages"]["r2"]=dict(status="PASS",exit=0)
        check_suite(x,"r2",complete=True)
        with self.assertRaises(ValueError):
            check_suite(x,"pr6")
        x["stages"]["unit/test_bayes"]["skipped"]=1
        with self.assertRaises(ValueError):
            check_suite(x,"r2")

    def test_geometry_reference_requires_every_fj_and_column(self):
        from tools.review_formal import compare_topology
        with tempfile.TemporaryDirectory() as t:
            path=Path(t)/"rows.csv"
            row=dict(fj="FJ1",vertices_stored=4,vertices_merged=4,faces=4,boundary_edges_merged=0,
                     boundary_edges_stored=0,closed=True,nonmanifold_edges=0,
                     components=1,duplicate_faces=0,volume_cm3=1.23457,stated_volume_cm3=1.24)
            with path.open("w",newline="",encoding="utf-8") as stream:
                writer=csv.DictWriter(stream,fieldnames=row)
                writer.writeheader()
                writer.writerow(row)
            g=dict(vertices=4,welded_vertices=4,faces=4,boundary_edges=0,boundary_edges_stored=0,
                   closed=True,nonmanifold_edges=0,components=1,duplicate_faces=0,
                   signed_volume=1234.5678,stated_volume_cm3=1.24)
            self.assertEqual(compare_topology({"FJ1":g},path)["meshes"],1)
            for d in [{}, {"FJ1":dict(g,faces=5)}, {"FJ1":dict(g,signed_volume=1234.5)}]:
                with self.assertRaises(ValueError):
                    compare_topology(d,path)


@unittest.skipIf(np is None,"R2 local research requires NumPy")
class Impedance(unittest.TestCase):
    def test_impedance_matches_production_on_both_beds(self):
        from hh.renal import Bed,cycle
        from tools.rcr_inverse import rate,coefficients,inverse
        for rp in [2.,4.]:
            for n in (5,60,120,240,480):
                q=cycle(Bed(rp=rp),n)[0]
                m,h=coefficients([row["qin_ml_s"] for row in q])
                t=inverse(90/m,15/h[0],rate(steps=n))
                np.testing.assert_allclose(t,[rp,8.,.12],rtol=2e-12,atol=0.)

    def test_positive_passive_impedances_only(self):
        from tools.rcr_inverse import inverse,rate,coefficients,design
        for zinput in (12.,0.,12+1j,15+1j,np.nan):
            with self.assertRaises(ValueError):
                inverse(12.,zinput,rate())
        for k in (0,-1,1.,True,2):
            with self.assertRaises(ValueError):
                rate(steps=k)
        for a in ([1,2], [5,6,7,np.inf]):
            with self.assertRaises(ValueError):
                coefficients(a)
        with self.assertRaises(ValueError):
            design((4,8,.12),["qin"],noise={"qin":-1})

    def test_identifiability(self):
        from tools.rcr_inverse import design,bound
        for signals,n,lag in [(["qout"],2,False),(["qin"],3,False),(["qin"],3,True)]:
            j=design([4.,8.,.12],signals,fit_delay=lag)
            self.assertEqual(np.linalg.matrix_rank(j),n)
            if n<j.shape[1]:
                with self.assertRaises(ValueError):
                    bound(j)
        j=design([4.,8.,.12],["qin"],fit_delay=True,harmonics=((1,15.),(2,4.)))
        self.assertEqual(np.linalg.matrix_rank(j),4)

    def test_all_frequency_derivatives(self):
        from tools.rcr_inverse import rate,gains,derivatives
        theta=np.array([4.,8.,.12])
        for z in (0,rate(),rate(2),rate(steps=60)):
            for k in range(3):
                delta=np.eye(3)[k]*1e-6
                a,b=[gains(theta*np.exp(d),z) for d in (delta,-delta)]
                for signal,result in derivatives(theta,z).items():
                    self.assertLess(abs((a[signal]-b[signal])/2e-6-result[k]),2e-10)

    def test_two_frequency_recovery_and_rank_defect(self):
        from tools.clock_offset import predictions,fit
        theta=np.log([4.,8.,.12])
        actual=np.array([np.r_[theta,lag] for lag in (-.01,0.,.005,.01)])
        observed,j=predictions(actual,True)
        sol,ss,_=fit(observed,True)
        np.testing.assert_allclose(actual,sol,atol=1e-11)
        self.assertLess(ss.max(),1e-14)
        self.assertGreater(fit(observed,False)[1][2],10)
        for k in range(4):
            d=np.eye(4)[k]*1e-6
            expected=(predictions(actual+d,True)[0]-predictions(actual-d,True)[0])/2e-6
            np.testing.assert_allclose(j[:,:,k],expected,atol=2e-9,rtol=1e-9)

    def test_pressure_scale_is_invisible_to_flow(self):
        from tools.rcr_inverse import gains,rate
        theta=np.array([4.,8.,.12])
        for f in (.95,1.02):
            for s in (0,rate(),rate(steps=60)):
                altered=gains(theta*[1/f,1/f,f],s)
                for label in ("qin","qout"):
                    self.assertAlmostEqual(abs(altered[label]-f*gains(theta,s)[label]),0,places=13)

    def test_sobol_and_coordinates(self):
        from tools.recheck_bayes import transform,sobol
        t=transform(np.log([12.,.32,.5]))
        np.testing.assert_allclose(t,[4.,8.,.12])
        for i,row in enumerate(sobol(16)):
            if i in (0,3):
                self.assertLess(abs(row["total"][2]),1.e-12)
            self.assertTrue(sum(row["first_order"])<=1+1e-9<=sum(row["total"])+1e-9)
            self.assertTrue(np.all(np.array(row["first_order"])<=np.array(row["total"])+1.e-9))
