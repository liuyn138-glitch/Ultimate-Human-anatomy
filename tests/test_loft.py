import math
import unittest

try:
    import numpy as np
except ImportError:
    np = None


@unittest.skipIf(np is None,"research/renal_lumen requires NumPy")
class Loft(unittest.TestCase):
    def setUp(self):
        from research.renal_lumen.rings import Track, Section
        z=np.arange(5,dtype=float)
        p=np.column_stack((0*z,z*0,z))
        t=np.tile([0,0,1.],(5,1))
        self.track=Track.create(p,t)
        angles=np.arange(48)*math.tau/48
        self.circle=np.column_stack((np.cos(angles),np.sin(angles)))
        self.seq=[Section(i,np.roll(self.circle, i*5, axis=0)) for i in range(5)]

    def test_exact_regular_polygon_cylinder(self):
        from research.renal_lumen.rings import loft
        from research.renal_lumen.intersections import screen
        x,parts,result=loft(self.track,self.seq,48)
        area=24*math.sin(math.tau/48)
        self.assertAlmostEqual(result["signed_volume"],4*area,places=12)
        self.assertLess(result["area_closure"],1e-14)
        self.assertEqual(screen(x,np.vstack(parts)),{})
        scaled=loft(self.track,self.seq,48,scale=.8)[2]
        self.assertAlmostEqual(scaled["signed_volume"]/result["signed_volume"],.64)
        self.assertAlmostEqual(result["surface_area"],2*area+4*96*math.sin(math.pi/48))

    def test_winding_and_degenerate_inputs_rejected(self):
        from research.renal_lumen.rings import Section,loft,simple
        for bad in [self.seq[::-1],self.seq[:1]*3,[self.seq[0],Section(1,self.circle[::-1])]]:
            with self.assertRaises(ValueError):
                loft(self.track,bad,48)
        for poly in (np.array([[0,0],[2,0],[0,2],[1,-1.]]),
                     np.array([[0,0],[1.,0],[1.,0],[0.,1.]]),
                     np.zeros((3,2))):
            with self.assertRaises(ValueError):
                simple(poly)
        with self.assertRaises(ValueError):
            loft(self.track,self.seq,48,scale=-.1)

    def test_frame_transport_under_rigid_motion(self):
        from research.renal_lumen.rings import Track,loft,Section
        p=self.track.origins
        angle=.57
        c,s=math.cos(angle),math.sin(angle)
        rot=np.array([[1.,0.,0.],[0.,c,-s],[0.,s,c]])
        q=Track.create(p@rot.T+[8.,-2.,16.],self.track.tangents@rot.T)
        base=loft(self.track,self.seq,48)[2]
        self.assertAlmostEqual(loft(q,self.seq,48)[2]["signed_volume"],base["signed_volume"],places=12)
        self.assertLess(np.max(abs(q.basis@np.transpose(q.basis,(0,2,1))-np.eye(2))),1e-13)
        with self.assertRaises(ValueError):
            Track.create(p,-self.track.tangents)

    def test_reconstruction_without_access_to_target_contour(self):
        from research.renal_lumen.rings import interpolate,error,Section
        from tools.gap_study import log_shape
        for method in ("transport","chord"):
            pred=interpolate(self.track,self.seq[1],self.seq[3],2,48,method)
            self.assertLess(max(error(self.seq[2].xy,pred).values()),1e-12)
        left,right=Section(1,self.circle*.5),Section(3,self.circle*2)
        pred=log_shape(self.track,left,right,2,48)
        self.assertLess(max(error(self.circle,pred).values()),1e-12)

    def test_torus_segment(self):
        from research.renal_lumen.rings import Track, Section, loft, interpolate, error
        from research.renal_lumen.intersections import screen
        a=np.linspace(-.7,.7,9)
        p=np.column_stack((8*np.cos(a),8*np.sin(a),0*a))
        t=np.column_stack((-np.sin(a),np.cos(a),0*a))
        tr=Track.create(p,t)
        seq=[Section(i,self.circle) for i in range(9)]
        x,parts,m=loft(tr,seq,48)
        section_area=24*math.sin(math.tau/48)
        self.assertAlmostEqual(m["signed_volume"],section_area*8*8*math.sin(1.4/8),places=11)
        self.assertEqual(screen(x,np.vstack(parts)),{})
        method={k:error(self.circle,interpolate(tr,seq[2],seq[6],4,48,k)) for k in ("chord","transport")}
        self.assertLess(method["transport"]["relative_centroid_distance"],1e-12)
        self.assertGreater(method["chord"]["relative_centroid_distance"],.4)

    def test_intersection_detector_on_exact_binary_coordinates(self):
        from research.renal_lumen.intersections import screen
        tri=np.array([[0.,0.,0.],[1.,0.,0.],[0.,1.,0.],[.1,.1,-1.],[.1,.1,1.],[.25,.25,1.]])
        faces=np.array([[0,1,2],[3,4,5]])
        self.assertEqual(screen(tri,faces),{"crossing":1})
        tri[3:,2]=1
        tri[3,:2]=(.2,.1)
        self.assertEqual(screen(tri,faces),{})
