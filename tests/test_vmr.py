import base64
import hashlib
import io
import json
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest
import zipfile
import zlib

from tools.vmr_geometry import LOCK, MODELS, contract, payload, read_range

try:
    import numpy as np
except ImportError:
    np = None


class AllowedMembers(unittest.TestCase):
    def test_no_images_or_executables(self):
        data = json.loads(LOCK.read_bytes())
        self.assertEqual(set(data),set(MODELS))
        self.assertEqual(sum(len(i["members"]) for i in data.values()),36)
        for key, record in data.items():
            self.assertEqual({a:r["member"] for a,r in record["members"].items()}, contract(key))
            self.assertTrue(all(a=="LICENSE" or Path(a).suffix in {".ctgr",".pth",".mdl",".vtp"}
                                for a in contract(key)))
            self.assertEqual(record["members"]["LICENSE"]["sha256"],
                             hashlib.sha256(LOCK.with_name("LICENSE.vmr").read_bytes()).hexdigest())

    def test_reject_bad_range_before_network(self):
        project = next(iter(MODELS))
        for lo,n in [(-1,1),(0,0),(1,2**30),(MODELS[project][0]-6,7)]:
            with self.assertRaises(ValueError):
                read_range(project,lo,n)

    def test_exact_zip_boundaries(self):
        for fmt in (zipfile.ZIP_STORED,zipfile.ZIP_DEFLATED):
            stream=io.BytesIO()
            data=b"synthetic test only"*256
            with zipfile.ZipFile(stream,"w",fmt) as z:
                z.writestr("mock.vtp",data)
            with zipfile.ZipFile(stream) as z:
                record=z.getinfo("mock.vtp")
                entry=stream.getvalue()[:z.start_dir]
                self.assertEqual(payload(entry,record),data)
                for invalid in [entry[:12],entry[:-1],entry+b"\0",entry.replace(b"mock",b"fake"),
                                entry[:14]+bytes(4)+entry[18:]]:
                    with self.assertRaises(ValueError):
                        payload(invalid,record)


@unittest.skipIf(np is None,"research/renal_lumen requires NumPy")
class PolyData(unittest.TestCase):
    def test_zlib_blocks_and_overrun(self):
        from research.renal_lumen.vtp import block
        chunks=[zlib.compress(x) for x in (b"abcd", b"ab")]
        encoded=base64.b64encode(struct.pack("<5I",2,4,2,*map(len,chunks)))+base64.b64encode(b"".join(chunks))
        self.assertEqual(block(b"prefix"+encoded,6,6),b"abcdab")
        for invalid,n in [(encoded,5),(encoded[:-4],6),(encoded[:-4]+b"AAAA",6),
                          (base64.b64encode(struct.pack("<3I",2**24,1,1)),6)]:
            with self.assertRaises(ValueError):
                block(invalid,0,n)

    def test_xml_without_entity_or_dtd(self):
        from research.renal_lumen.vtp import xml
        with TemporaryDirectory() as d:
            p=Path(d)/"mesh.vtp"
            p.write_bytes(b'<!DOCTYPE project [<!ENTITY msg "test">]><a>&msg;</a>')
            with self.assertRaises(ValueError):
                xml(p)

    def test_triangle_label_orientation(self):
        from tools.vmr_ports import canonical_faces
        a=np.array([[1,3,5],[7,9,4]])
        self.assertTrue(np.array_equal(canonical_faces(a),canonical_faces(np.roll(a[::-1],1,axis=1))))
        self.assertFalse(np.array_equal(canonical_faces(a),canonical_faces(a[:,::-1])))

    def test_surface_boundary_winding_and_scale(self):
        from research.renal_lumen.surfaces import topology, measure_closed, disk
        x=np.array([[0.,0.,0.],[1.,0.,0.],[0.,1.,0.],[0.,0.,1.]])
        f=np.array([[0,2,1],[0,1,3],[0,3,2],[1,2,3]])
        self.assertAlmostEqual(measure_closed(x,f)["signed_volume"],1/6)
        self.assertAlmostEqual(measure_closed(x*10+15,f)["signed_volume"],1000/6)
        self.assertEqual(topology(f[1:],4).boundary,[[0,1,2]])
        ring,n,_,a,_=disk(x[:3],f[:1])
        self.assertEqual(ring,[0,2,1])
        self.assertAlmostEqual(a,.5)
        self.assertAlmostEqual(n[2],-1.)
        for bad in (f[1:], f[:,::-1], np.vstack([f,f[0]]), np.vstack([f[0,::-1],f[1:]])):
            with self.assertRaises(ValueError):
                measure_closed(x,bad)

    def test_pinched_fans_and_disconnected_surfaces(self):
        from research.renal_lumen.surfaces import topology
        f=np.array([[0,2,1],[0,1,3],[0,3,2],[1,2,3]])
        with self.assertRaisesRegex(ValueError,"disconnected mesh"):
            topology(np.vstack([f,f+4]),8)
        with self.assertRaisesRegex(ValueError,"vertex fan"):
            topology(np.vstack([f,np.where(f==0,0,f+3)]),7)
