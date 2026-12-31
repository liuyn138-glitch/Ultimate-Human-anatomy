import json
import tempfile
import unittest
from pathlib import Path
from importlib.util import find_spec

try:
    import numpy as np
except ImportError:
    np=None

ROOT=Path(__file__).resolve().parents[1]


@unittest.skipIf(np is None,"renal research requires NumPy")
class Profiles(unittest.TestCase):
    def setUp(self):
        from research.renal_lumen.profiles import Patch
        a=np.arange(8)*np.pi/4
        self.p=Patch.fan(np.column_stack((np.cos(a),np.sin(a))))

    def test_gradient_reproduces_linear_field(self):
        for patch in (self.p,self.p.refine()):
            area,g=patch.elements()
            f=patch.xy@np.array([2.,-3.])+4.
            grad=np.einsum("ij,ijk->ik",f[patch.f],g)
            self.assertLess(np.max(abs(grad-[2.,-3.])),1e-13)
            self.assertAlmostEqual(area.sum(),2*np.sqrt(2))
        q=self.p.refine()
        self.assertEqual((len(q.xy),len(q.f),len(q.rim)),(25,32,16))
        q.f[1]=q.f[1,::-1]
        with self.assertRaisesRegex(ValueError,"inverted"):
            q.elements()

    def test_analytic_quadratic_flux(self):
        from research.renal_lumen.profiles import disk_flux
        a,b=disk_flux(32),disk_flux(64)
        self.assertAlmostEqual(a["circle_ml_s"],.3*np.pi)
        self.assertAlmostEqual(a["polygon_ml_s"],a["out_ml_s"])
        self.assertAlmostEqual(b["in_ml_s"],-b["out_ml_s"])
        self.assertGreater(a["relative_to_disk"]/b["relative_to_disk"],15.)
        with self.assertRaises(ValueError):
            disk_flux(3,0)

    def test_flux_sign_units_and_tangent(self):
        from research.renal_lumen.profiles import signed_integral
        p=np.array([[0.,0,0],[2.,0,0],[0,5.,0]])
        f=np.array([[0,1,2]])
        vel=np.array([[0.,0,0],[0,0,300.],[0.,0,300.]])
        self.assertEqual(signed_integral(p,f,vel),1.)
        self.assertEqual(signed_integral(p,f[:,::-1],vel),-1.)
        self.assertEqual(signed_integral(p,f,vel[:,::-1]),0.)
        with self.assertRaises(ValueError):
            signed_integral(p,f,vel*np.nan)

    def test_replay_sign_scale_and_input_drift(self):
        from research.renal_lumen.profiles import read_cycle,replay
        flow=ROOT/"examples/renal.csv"
        cycle=read_cycle(flow)
        with tempfile.TemporaryDirectory() as d:
            changed=Path(d)/"changed.csv"
            changed.write_bytes(flow.read_bytes().replace(b"95.",b"96.",1))
            with self.assertRaises(ValueError):
                read_cycle(changed)
        data=json.loads((ROOT/"reports/codex/lumen/ports.json").read_bytes())
        gains={p["port_id"]:p["nominal_flux_sign"] for s in data["segments"] for p in s["ports"]}
        values,rows=replay(data,cycle,gains)
        self.assertEqual(len(rows),960)
        self.assertAlmostEqual(values["left_rp_x2_L"]["a_out_mean_ml_s"],7.5)
        self.assertAlmostEqual(values["left_rp_x2_R"]["v_in_mean_ml_s"],-9.)
        for v in (-1.,.001,1000.,float("inf")):
            with self.assertRaises(ValueError):
                replay(data,cycle,dict(gains,LRA_OUT=v))

    @unittest.skipUnless(find_spec("scipy"),"optional P1 solve requires SciPy")
    def test_manufactured_order_and_homogeneous_balance(self):
        from research.renal_lumen.profiles import solve,exact_value,manufactured_error
        p=self.p
        norms=[]
        for _ in range(3):
            p=p.refine()
            phi,_=solve(p,exact_value)
            norms.append(manufactured_error(p,phi))
        self.assertGreater(norms[-2]["l2"]/norms[-1]["l2"],3.8)
        self.assertGreater(norms[-2]["h1_seminorm"]/norms[-1]["h1_seminorm"],1.95)
        phi,m=solve(p)
        self.assertEqual(abs(phi[p.rim]).max(),0.)
        self.assertLess(m["energy_residual_relative"],1e-11)
        self.assertLess(m["reaction_residual_relative"],1e-11)

    @unittest.skipUnless(find_spec("scipy"),"optional P1 solve requires SciPy")
    def test_profile_under_tilt_and_translation(self):
        from research.renal_lumen.profiles import templates
        x,y=self.p.xy[1:].T
        base=np.array([-15.,-80.,1040.])
        pts=np.column_stack((.8*x,y,-.6*x))+base
        port=dict(centroid_mm=base,outward_normal=[.6,0.,.8],ring_indices=list(range(8)),
                  nominal_flux_sign=-1,area_mm2=2*np.sqrt(2))
        for (q,f,phi,v),info in templates(pts,port,3):
            self.assertAlmostEqual(info["signed_unit_flow_ml_s"],-1.)
            self.assertLessEqual(np.max(v@port["outward_normal"]),0.)
        with self.assertRaises(ValueError):
            list(templates(pts,dict(port,area_mm2=1.),1))
