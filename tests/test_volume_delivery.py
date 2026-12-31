"""Offline review payload and synthetic archive integrity checks."""
import csv
from hashlib import sha256
from importlib.util import find_spec
import json
from pathlib import Path
import tempfile
import unittest
from zipfile import ZipFile

REPORT = Path(__file__).resolve().parents[1]/"reports/codex/lumen/volume"
ADVANCED = all(find_spec(k) for k in ("numpy","scipy","vtkmodules"))


class ReleaseEvidence(unittest.TestCase):
    def test_face_records_cover_each_cap_once(self):
        with (REPORT/"face-flux.csv").open(encoding="ascii", newline="") as f:
            rows = list(csv.DictReader(f))
        studies = json.loads((REPORT/"volumes.json").read_bytes())
        seen = set()
        for s in studies["segments"]:
            base = s["wall_faces"]
            for role, sign in (("IN",-1),("OUT",1)):
                pid = s["id"]+"_"+role
                seen.add(pid)
                table = [r for r in rows if r["port"] == pid]
                count = s["projection"][pid]["target_triangles"]
                self.assertEqual([int(r["boundary_face"]) for r in table],list(range(base,base+count)))
                base += count
                self.assertTrue(all(0 <= int(r["owner_tet"]) < s["cells"] and
                                    int(r["opposite_local_vertex"]) in range(4)
                                    and 0 < float(r["cell_shape_q"]) <= 1 and
                                    float(r["area_mm2"]) > 0 and float(r["cell_volume_mm3"]) > 0
                                    for r in table))
                q, control = [[float(r[k]) for r in table]
                              for k in ("intersection_ml_s_at_1","centroid_ml_s_at_1")]
                self.assertAlmostEqual(sum(q), sign, places=10)
                self.assertAlmostEqual(sum(control), sign, places=10)
                self.assertAlmostEqual(sum(abs(a-b) for a,b in zip(q, control, strict=True))/2,
                                       s["projection"][pid]["centroid_half_l1_relative"], places=10)
            self.assertEqual(base, s["wall_faces"]+s["cap_faces"])
        self.assertEqual({r["port"] for r in rows}, seen)
        self.assertEqual(len(rows),5952)

    def test_browser_coverage_and_binding(self):
        page = json.loads((REPORT/"browser.json").read_bytes())
        for key, name in [("volume_report_sha256","volumes.json"),("csv_sha256","face-flux.csv")]:
            self.assertEqual(page[key],sha256((REPORT/name).read_bytes()).hexdigest())
        self.assertEqual((page["faces_activated"],page["phase_samples"],page["pointer_clicks"]),
                         (5952,3840,16))
        self.assertEqual(page["errors_or_network_requests"],[])
        self.assertEqual(len(set(page["simulated_widths"])),16)


@unittest.skipUnless(ADVANCED, "requires NumPy, SciPy and VTK")
class BundleTests(unittest.TestCase):
    def test_archive_rejects_foreign_or_modified_member(self):
        from tools.bundle_volume import MEMBERS, write_zip, read_zip, digest
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)/"sample.zip"
            data = {k:("sample "+k).encode() for k in MEMBERS}
            expected = {k:digest(v) for k,v in data.items()}
            write_zip(p,data)
            self.assertEqual(read_zip(p, expected),data)
            with self.assertRaises(FileExistsError):
                write_zip(p,data)
            with self.assertRaises(ValueError):
                read_zip(p,dict(expected, **{"LRA.vtu":"0"*64}))
            with ZipFile(p,"a") as z:
                z.writestr("../foreign","unauthorized")
            with self.assertRaises(ValueError):
                read_zip(p,expected)
            with self.assertRaises(ValueError):
                write_zip(Path(tmp)/"extra.zip", {**data,"wrong":b"file"})

    def test_empty_mesh_folder_refused(self):
        from tools.audit_volume import checked_paths
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                checked_paths(Path(tmp),json.loads((REPORT/"volumes.json").read_bytes()))

    def test_markup_in_payload_refused(self):
        from tools.pack_volume_page import render
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                render(dict(untested="</script>"),Path(tmp)/"bad")
