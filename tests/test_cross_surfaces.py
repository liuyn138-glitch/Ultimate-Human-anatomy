import itertools
import unittest
try:
    import numpy as np
except ImportError:
    np=None


@unittest.skipIf(np is None,"Spatial audit needs NumPy")
class CrossMesh(unittest.TestCase):
    def test_hierarchy_and_interval_sweep_match_exhaustive(self):
        from tools.cross_surfaces import candidates
        from tools.cross_verify import sweep
        rng=np.random.default_rng(1257)
        for n,m in [(1,1),(4,11),(11,7),(19,40),(41,8)]:
            pos=rng.integers(-50,51,size=(m+n,1,3))
            tri=pos+rng.integers(-17,18,size=(m+n,3,3))
            tri[n,0]=tri[0,2]
            lo,hi=tri.min(1),tri.max(1)
            expected=[(i,j) for i,j in itertools.product(range(n),range(n,n+m))
                      if np.all(lo[i]<=hi[j]) and np.all(lo[j]<=hi[i])]
            owner=np.r_[np.zeros(n,int),np.ones(m,int)]
            first=[(i,j) for a,b in candidates(tri,owner,limit=3) for i,j in zip(a,b)]
            second=[(i,n+j) for a,b in sweep((lo[:n].T,hi[:n].T),(lo[n:].T,hi[n:].T),limit=64)
                    for i,j in zip(a,b)]
            self.assertEqual(sorted(first),expected)
            self.assertEqual(sorted(second),expected)
            self.assertGreater(len(expected),0)

    def test_exclude_one_mesh_without_suppressing_contacts(self):
        from tools.cross_surfaces import candidates
        identical=np.zeros((11,3,3),np.int64)
        self.assertFalse(list(candidates(identical,np.zeros(11,np.int32))))
        owner=np.arange(11)%3
        found=[(int(i),int(j)) for a,b in candidates(identical,owner,2) for i,j in zip(a,b)]
        self.assertEqual(sorted(found),[(i,j) for i,j in itertools.combinations(range(11),2)
                                        if owner[i]!=owner[j]])

    def test_exact_classification_and_degeneracy(self):
        from tools.cross_surfaces import evaluate
        a=np.array([[0,0,0],[6,0,0],[0,6,0]])
        tri=np.stack([a,a[::-1],a+[6,0,0],np.array([[2,2,-1],[2,2,1],[3,2,1]]),
                      np.array([[0,0,0],[0,1,0],[0,2,0]])])
        left,right=np.zeros(4,int),np.arange(1,5)
        counts,examples=evaluate(tri,np.array([0,1,5]),{0,1},(left,right))[(0,1)]
        self.assertEqual(counts["tested"],3)
        self.assertEqual(counts["sat_checked"],3)
        self.assertEqual(counts["degenerate_pairs"],1)
        self.assertEqual(counts["identical_triangles"],1)
        self.assertEqual(counts["contact"],1)
        self.assertEqual(counts["crossing"],1)
        self.assertEqual(examples["degenerate_pairs"],(1,4))

    def test_archive_coordinates_share_an_exact_scale(self):
        from tools.cross_surfaces import decimal_points, SCALE
        a=decimal_points([b"v 1.25 1e-11 -0.003",b"v 1.250000 0 0"],[0,0])
        self.assertEqual(int(a[0,0]),int(a[1,0]))
        self.assertEqual(int(a[0,1]),10)
        self.assertEqual(int(a[0,2]),-3*SCALE//1000)
        for value in (b"1.0000000000001",b"nan",b"1e9"):
            with self.assertRaises(ValueError):
                decimal_points([b"v 0 "+value+b" 0"],[1])
