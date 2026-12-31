"""Analytic, malformed and mirrored test cases. No local archive required."""
import json
from pathlib import Path
import tempfile
import unittest
from copy import deepcopy

try:
    import numpy as np
except ImportError:
    np=None


@unittest.skipIf(np is None,"renal geometry tests require NumPy")
class Trunks(unittest.TestCase):
    def setUp(self):
        from research.renal_lumen.cuts import Mesh
        from research.renal_lumen.rings import triangles
        a=np.array([[-1.,-1.],[1.,-1.],[1.,1.],[-1.,1.]])
        self.pts=np.vstack((np.c_[a,np.zeros(4)],np.c_[a,np.full(4,4.)],[0.,0.,0.],[0.,0.,4.]))
        self.parts=triangles(2,4)
        self.f=np.vstack(self.parts)
        self.mesh=Mesh("prism",self.pts,self.f,np.arange(1,11))
        self.z=np.array([0.,0.,1.])

    def test_transverse_and_oblique_trace(self):
        from research.renal_lumen.cuts import section,cut
        for axis in (self.z,-self.z,self.z+[.25,.1,0.]):
            r=section(self.mesh,[0,0,2],axis)
            self.assertAlmostEqual(r.area,4*np.linalg.norm(axis))
            np.testing.assert_allclose(r.center,[0,0,2],atol=1e-14)
            self.assertEqual(len(r.edges),8)
            for i,((a,b),weight) in enumerate(zip(r.edges,r.fractions)):
                self.assertIn(a-1,self.f[r.triangles[i]-1])
                self.assertIn(b-1,self.f[r.triangles[i]-1])
                np.testing.assert_allclose((1-weight)*self.pts[a-1]+weight*self.pts[b-1],r.xyz[i])
        self.assertEqual(cut(self.mesh,[0,0,8],self.z),[])

    def test_capped_subdivision_and_mirrored_winding(self):
        from research.renal_lumen.cuts import clip
        from research.renal_lumen.intersections import screen
        from research.renal_lumen.trunks import cap_geometry
        x,parts,source,m=clip(self.mesh,[0,0,.5],[0,0,3])
        self.assertAlmostEqual(m["signed_volume"],10)
        self.assertAlmostEqual(m["surface_area"],28)
        self.assertEqual(len(source),len(parts[0]))
        self.assertFalse(screen(x,np.vstack(parts)))
        self.assertAlmostEqual(cap_geometry(x,parts[1])[1]@self.z,-1.)
        self.mesh.xyz[:,0]*=-1
        with self.assertRaisesRegex(ValueError,"inward"):
            clip(self.mesh,[0,0,.5],[0,0,3])
        self.mesh.faces=self.mesh.faces[:,::-1]
        self.assertAlmostEqual(clip(self.mesh,[0,0,.5],[0,0,3])[-1]["signed_volume"],10)

    def test_no_vertex_guess_or_nearest_loop(self):
        from research.renal_lumen.cuts import section,cut,Mesh
        for pos,dir in [([0,0,0],self.z),([0,0,1.e-12],self.z),
                        ([0,0,2],[0,0,0]),([np.nan,0,2],self.z)]:
            with self.assertRaises(ValueError):
                section(self.mesh,pos,dir)
        m=Mesh("two",np.vstack((self.pts,self.pts+[5.,0,0])),
               np.vstack((self.f,self.f+10)),np.arange(1,21))
        self.assertEqual(len(cut(m,[0,0,2],self.z)),2)
        with self.assertRaisesRegex(ValueError,"one"):
            section(m,[0,0,2],self.z)

    def test_disjoint_contact_intersection_enclosure(self):
        from research.renal_lumen.intersections import relation,screen
        from research.renal_lumen.clearance import nearest
        a=self.pts,self.f
        b=self.pts*.5+[0,0,1],self.f
        self.assertEqual(relation(b,a)["state"],"first_inside_second")
        self.assertEqual(relation(a,b)["state"],"second_inside_first")
        self.assertAlmostEqual(nearest(b,{"outer":a})["gap_mm"],.5)
        for off,want in [(1.5,"intersect"),(2.,"intersect"),(2.01,"separate")]:
            c=self.pts+[off,0,0],self.f
            self.assertEqual(relation(a,c)["state"],want)
        self.assertAlmostEqual(nearest(a,{"c":c,"far":(self.pts+[20.,0,0],self.f)})["gap_mm"],.01)
        with self.assertRaises(ValueError):
            screen(self.pts,-self.f)

    def test_edge_edge_distance_and_parallel_projection(self):
        from research.renal_lumen.clearance import closest_features
        u=np.array([[[-1.,0.,0.],[1.,0.,0.],[0.,0.,-1.]]])
        v=np.array([[[0.,-1.,.25],[0.,1.,.25],[0.,0.,2.]]])
        d,p,q=closest_features(u,v)
        self.assertAlmostEqual(d[0],.25**2)
        np.testing.assert_allclose(p,[[0,0,0]],atol=1e-14)
        np.testing.assert_allclose(q,[[0,0,.25]],atol=1e-14)
        self.assertAlmostEqual(closest_features(u,u*.4+[0.,2.,-.1])[0][0],4.)

    def test_roundtrip_and_tamper(self):
        from research.renal_lumen.exchange import tagged,load_tagged
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"mesh.vtp"
            tagged(path,self.pts,self.parts)
            v,f,z,src=load_tagged(path)
            np.testing.assert_array_equal(v,self.pts)
            np.testing.assert_array_equal(f,self.f)
            np.testing.assert_array_equal(np.bincount(z),[8,4,4])
            self.assertFalse(src.any())
            original=path.read_bytes()
            for corrupt in (original.replace(b'Name="Zone"',b'Name="Tag"'),
                            original.replace(b"0 0 0 0 0 0 0 0 1 1",b"1 0 0 0 0 0 0 0 1 1"),
                            original.replace(b'Float64',b'Float32')):
                path.write_bytes(corrupt)
                with self.assertRaises(ValueError):
                    load_tagged(path)

    def test_guide_coordinate_frame_and_direction(self):
        from research.renal_lumen.trunks import read_guides,GUIDES,TARGETS
        self.assertEqual(list(read_guides()),list(TARGETS))
        spec=json.loads(GUIDES.read_bytes())
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"guides.json"
            for key,value in (("fj","FJ2038"),("planes",[[2.,1,0],[1.,1,0]]),
                              ("planes",[[-2.,1,0],[-1.,1,0]]),("trim_mm",[1.e3,0])):
                m=deepcopy(spec)
                m["segments"]["LRA"][key]=value
                p.write_text(json.dumps(m))
                with self.assertRaises(ValueError):
                    read_guides(p)

    def test_deny_duplicate_and_nonfinite_json(self):
        from research.renal_lumen.ports import read
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"review.json"
            for message in ('{"name":"a","name":"b"}','{"name":1e999}','{"n":NaN}'):
                p.write_text(message)
                with self.assertRaises(ValueError):
                    read(p)

    def test_actual_port_identity_negative_cases(self):
        from research.renal_lumen.ports import read,check_meta
        path=Path(__file__).resolve().parents[1]/"reports/codex/lumen/ports.json"
        data=read(path)
        check_meta(data)
        for key,value in (("port_id","LRA_OUT"),("role","OUT"),("side","R"),("zone",True),
                          ("nominal_flux_sign",1),("area_mm2",1e4),("fj","FJ2038"),
                          ("outward_normal",[1.,0,0]),("centroid_mm",[-10.,0,0])):
            m=deepcopy(data)
            m["segments"][0]["ports"][0][key]=value
            with self.assertRaises(ValueError):
                check_meta(m)
        m=deepcopy(data)
        m["segments"][1]=m["segments"][0]
        with self.assertRaises(ValueError):
            check_meta(m)
        data["units"]["length"]="m"
        with self.assertRaises(ValueError):
            check_meta(data)

    def test_witness_and_bad_gap(self):
        from tools.shift_ports import shift_tests
        from research.renal_lumen.clearance import nearest
        a=self.pts,self.f
        b=self.pts+[2.125,0,0],self.f
        w=nearest(a,{"b":b})
        states=shift_tests(a,b,w)["results"]
        self.assertEqual([r["state"] for r in states],["separate"]*4+["intersect"]*3)
        w["gap_mm"]*=2
        with self.assertRaises(ValueError):
            shift_tests(a,b,w)
