"""Tests for mesh metrics and the atlas audit on synthetic, labelled fixtures.

The scene tests need an interpreter with bpy; set HEALTHHUB_BPY to its path.
They are reported as skipped, never as passed, when it is absent.
"""

from __future__ import annotations

import io
import json
import math
import os
import struct
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path

import atlas_check as atlas
import fixtures
from blend_fixture import FAULTS
from mesh import Mesh, MeshError, audit_mesh, parse_glb, read_glb, read_obj

HERE = Path(__file__).resolve().parent
CSV = HERE.parent / "examples" / "renal.csv"


class MeshMetrics(unittest.TestCase):
    def test_box(self):
        m = audit_mesh(fixtures.box((100, -50, 1000), (2, 3, 4)))
        self.assertAlmostEqual(m["signed_volume"], 24.0, places=9)
        self.assertAlmostEqual(m["area"], 52.0, places=9)
        self.assertTrue(m["closed"] and m["consistently_oriented"])
        self.assertEqual((m["euler_characteristic"], m["components"], m["inward_components"]), (2, 1, 0))

    def test_prism_volume(self):
        m = audit_mesh(fixtures.prism((0, 0, 0), (0, 3, 4), 2.0, sides=64))
        expected = 5 * 0.5 * 64 * 4 * math.sin(2 * math.pi / 64)
        self.assertAlmostEqual(m["signed_volume"], expected, places=9)

    def test_defects_are_measured(self):
        good = fixtures.box((0, 0, 0), (1, 1, 1))
        hole = audit_mesh(Mesh(good.vertices, good.faces[1:]))
        self.assertEqual((hole["boundary_edges"], hole["closed"]), (3, False))
        flipped = audit_mesh(Mesh(good.vertices, [good.faces[0][::-1]] + good.faces[1:]))
        self.assertEqual(flipped["misoriented_edges"], 3)
        inside_out = audit_mesh(Mesh(good.vertices, [f[::-1] for f in good.faces]))
        self.assertEqual(inside_out["inward_components"], 1)
        fin = audit_mesh(Mesh(good.vertices + [(3.0, 3.0, 3.0)], good.faces + [(good.faces[0][0], good.faces[0][1], 8)]))
        self.assertEqual(fin["nonmanifold_edges"], 1)
        double = audit_mesh(Mesh(good.vertices, good.faces + [good.faces[0]]))
        self.assertEqual(double["duplicate_faces"], 1)
        flat = audit_mesh(Mesh(good.vertices, good.faces + [(0, 0, 1)]))
        self.assertEqual(flat["degenerate_faces"], 1)
        two = audit_mesh(Mesh(good.vertices + [(x + 9, y, z) for x, y, z in good.vertices],
                              good.faces + [tuple(i + 8 for i in f) for f in good.faces]))
        self.assertEqual((two["components"], two["euler_characteristic"]), (2, 4))

    def test_split_vertices_are_welded(self):
        good = fixtures.box((5, 5, 5), (1, 2, 3))
        positions, _ = fixtures.flat_normals(good)
        split = Mesh(positions, [(i, i + 1, i + 2) for i in range(0, len(positions), 3)])
        self.assertEqual(audit_mesh(split)["welded_vertices"], 8)
        self.assertEqual(audit_mesh(split)["digest"], audit_mesh(good)["digest"])
        # Unmerged seams must not be mistaken for anatomical openings.
        self.assertEqual((audit_mesh(split)["boundary_edges_stored"], audit_mesh(split)["boundary_edges"]), (36, 0))

    def test_obj_reader(self):
        mesh = read_obj(b"# File ID: FJ1\nmtllib evil.mtl\nv 0 0 0\nv 1 0 0\nv 0 1 0\nf -3//1 2/3/4 3\n")
        self.assertEqual((mesh.faces, mesh.header["File ID"]), ([(0, 1, 2)], "FJ1"))
        for bad in (b"", b"v 0 0\n", b"v 0 0 nan\n", b"v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 4\n",
                    b"v 0 0 0\nv 1 0 0\nv 0 1 0\nf 0 1 2\n", b"v 0 0 0\nv 1 0 0\nf 1 2\n"):
            with self.subTest(bad=bad), self.assertRaises(MeshError):
                read_obj(bad)

    def test_glb_round_trip(self):
        document, nodes = read_glb(fixtures.write_glb(fixtures.renal_meshes()))
        self.assertIn("SYNTHETIC", document["asset"]["copyright"])
        self.assertEqual({n.fj for n in nodes}, set(atlas.ROLE_OF))
        kidney = next(n for n in nodes if n.fj == "FJ3145")
        self.assertAlmostEqual(audit_mesh(kidney.mesh)["signed_volume"] * 1e9, 44 * 34 * 96, delta=1)

    def test_glb_rejects_malformed_and_external_data(self):
        good = fixtures.write_glb(fixtures.renal_meshes())
        for bad in (b"", good[:-4], b"XXXX" + good[4:], good[:4] + struct.pack("<I", 1) + good[8:]):
            with self.assertRaises(MeshError):
                parse_glb(bad)
        text = json.dumps({"asset": {"version": "2.0"}, "buffers": [{"uri": "http://example.org/x.bin", "byteLength": 1}]}).encode()
        text += b" " * (-len(text) % 4)
        external = struct.pack("<4sII", b"glTF", 2, 20 + len(text)) + struct.pack("<I4s", len(text), b"JSON") + text
        with self.assertRaisesRegex(MeshError, "external"):
            parse_glb(external)


class AtlasAudit(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.folder = Path(self.dir.name) / "candidate"

    def failures(self, folder: Path | None = None) -> set[str]:
        self.result = atlas.run(folder or self.folder, CSV)
        return {r["code"] for r in self.result["checks"] if r["status"] == "FAIL"}

    def edit(self, name: str, change) -> None:
        path = self.folder / name
        data = json.loads(path.read_text(encoding="utf-8"))
        change(data)
        path.write_text(json.dumps(data), encoding="utf-8")

    def replace_glb(self, change) -> None:
        """Edit the JSON chunk of the fixture GLB in place."""
        path = self.folder / "renal.glb"
        document, binary = parse_glb(path.read_bytes())
        change(document)
        text = json.dumps(document).encode()
        text += b" " * (-len(text) % 4)
        path.write_bytes(struct.pack("<4sII", b"glTF", 2, 28 + len(text) + len(binary))
                         + struct.pack("<I4s", len(text), b"JSON") + text
                         + struct.pack("<I4s", len(binary), b"BIN\0") + binary)

    def test_clean_fixture_has_no_failures_but_is_not_a_pass(self):
        fixtures.write_candidate(self.folder)
        self.assertEqual(self.failures(), set())
        self.assertEqual(self.result["verdict"], "INCOMPLETE")
        status = {r["code"]: r["status"] for r in self.result["checks"]}
        self.assertEqual(status["A_FIXTURE"], "WARN")
        self.assertEqual(status["S_BLEND"], "BLOCKED_ASSET")
        self.assertEqual(status["G_LUMEN"], "WARN")

    def test_without_candidate_everything_else_is_blocked(self):
        result = atlas.run(None, CSV)
        self.assertEqual(result["verdict"], "INCOMPLETE")
        self.assertEqual({r["code"] for r in result["checks"] if r["status"] == "PASS"}, {"A_CONTRACT", "A_UBERON"})

    def test_missing_part_of_a_two_mesh_vein(self):
        meshes = fixtures.renal_meshes()
        del meshes["FJ3478"]
        fixtures.write_candidate(self.folder, meshes)
        self.assertLessEqual({"A_MISSING_PART", "T_MAPPING", "G_COVERAGE", "L_COVERAGE", "B_MAPPING"}, self.failures())

    def test_swapped_sides_are_caught_by_geometry_alone(self):
        """Labels, names and tables agree with each other; only positions disagree."""
        meshes = fixtures.renal_meshes()
        for left, right in (("FJ3145", "FJ3147"), ("FJ2046", "FJ2038"), ("FJ3477", "FJ3577"), ("FJ3478", "FJ3578")):
            a, b = meshes[left], meshes[right]
            meshes[left], meshes[right] = (*a[:2], b[2]), (*b[:2], a[2])
        fixtures.write_candidate(self.folder, meshes)
        self.assertEqual(self.failures(), {"G_SIDE", "L_SIDE"})

    def test_globally_mirrored_body(self):
        """Consistent mirroring is invisible to pairwise checks; the axis check sees it."""
        meshes = {fj: (fma, role, Mesh([(-x, y, z) for x, y, z in m.vertices], [f[::-1] for f in m.faces]))
                  for fj, (fma, role, m) in fixtures.renal_meshes().items()}
        fixtures.write_candidate(self.folder, meshes)
        self.assertEqual(self.failures(), {"G_SIDE", "L_SIDE"})
        detail = next(r["detail"] for r in self.result["checks"] if r["code"] == "G_SIDE")
        self.assertEqual(len(detail), 1)
        self.assertIn("+X = left", detail[0])

    def test_swapped_labels_in_the_index(self):
        fixtures.write_candidate(self.folder)

        def swap(data):
            for item in data["items"]:
                item["name"] = {"left kidney": "right kidney", "right kidney": "left kidney"}.get(item["name"], item["name"])
        self.edit("atlas.json", swap)
        self.assertEqual(self.failures(), {"A_LATERALITY_NAME"})

    def test_index_defects(self):
        def item(data, fj):
            return next(i for i in data["items"] if i["fj"] == fj)
        cases = {
            "A_DUPLICATE_ID": lambda d: d["items"].append(dict(d["items"][0])),
            "A_COUNT": lambda d: d.update(mesh_count=99),
            "A_MAPPING": lambda d: item(d, "FJ2046").update(role="renal_vein_L"),
            "A_AMBIGUOUS": lambda d: item(d, "FJ3145")["fma"].append("FMA7204"),
            "A_UNMAPPED": lambda d: d.update(unmapped=["FJ1"]),
            "A_ISA_GRAPH": lambda d: d["isa_edges"].append(["FMA7205", "FMA7203"]),
            "A_COMPOSITE": lambda d: (d["items"].append({"fj": "FJ9999", "member": "x.obj", "name": "kidney", "fma": ["FMA7205"],
                                                        "role": None, "focus": "FMA7205"}), d.update(mesh_count=12)),
            "A_SCHEMA": lambda d: d["items"][0].pop("fma"),
        }
        for code, change in cases.items():
            with self.subTest(code=code):
                folder = Path(self.dir.name) / code
                self.folder = fixtures.write_candidate(folder)
                self.edit("atlas.json", change)
                self.assertIn(code, self.failures())

    def test_official_table_disagrees(self):
        fixtures.write_candidate(self.folder)
        path = self.folder / "isa_element_parts.txt"
        path.write_text(path.read_text().replace("FMA14336\tleft renal vein\tFJ3478", "FMA14335\tright renal vein\tFJ3478"))
        self.assertEqual(self.failures(), {"T_MAPPING", "T_ATLAS"})

    def test_glb_defects(self):
        cases = {
            "L_TRANSFORM": lambda d: d["nodes"][3].update(scale=[-1, 1, 1]),
            "L_BOUNDS": lambda d: d["nodes"][3].update(translation=[0.001, 0, 0]),
            "L_IDENTITY": lambda d: d["nodes"][3]["extras"].update(hh_role="kidney_R"),
            "L_COVERAGE": lambda d: d["scenes"][0]["nodes"].pop(),
            "L_PARSE": lambda d: d.update(extensionsRequired=["KHR_draco_mesh_compression"]),
        }
        for code, change in cases.items():
            with self.subTest(code=code):
                self.folder = fixtures.write_candidate(Path(self.dir.name) / code)
                self.replace_glb(change)
                self.assertIn(code, self.failures())

    def test_binding_defects(self):
        def entry(data, fj):
            return next(i for i in data["items"] if i["fj"] == fj)
        cases = {
            "B_FIELD": lambda d: entry(d, "FJ3478").update(field="qin_ml_s"),
            "B_CONTEXT": lambda d: entry(d, "FJ1932").update(side="L", field="qin_ml_s"),
            "B_MAPPING": lambda d: d["items"].pop(),
            "B_FRAMES": lambda d: d.update(steps=[f * 8 + 8 for f in range(30)]),
        }
        for code, change in cases.items():
            with self.subTest(code=code):
                self.folder = fixtures.write_candidate(Path(self.dir.name) / code)
                self.edit("bindings.json", change)
                self.assertEqual(self.failures(), {code})

    def test_duplicate_geometry_and_open_surface(self):
        meshes = fixtures.renal_meshes()
        meshes["FJ3478"] = (*meshes["FJ3478"][:2], meshes["FJ3477"][2])
        aorta = meshes["FJ1932"][2]
        meshes["FJ1932"] = (*meshes["FJ1932"][:2], Mesh(aorta.vertices, aorta.faces[2:]))
        fixtures.write_candidate(self.folder, meshes)
        self.assertIn("G_DUPLICATE", self.failures())
        self.assertEqual({r["status"] for r in self.result["checks"] if r["code"] == "G_CLOSED"}, {"WARN"})

    def test_large_archives_are_measured_in_parallel_with_identical_results(self):
        buffer, members = io.BytesIO(), []
        with zipfile.ZipFile(buffer, "w") as archive:
            for i in range(60):
                name = f"FJ{8000 + i}"
                members.append((name, f"{name}.obj"))
                archive.writestr(f"{name}.obj", "v broken\n" if i == 7 else fixtures.to_obj(name, "FMA7203", fixtures.box((i, 0, 0), (1, 1, 1 + i))))
        parallel = atlas.measure_all(buffer.getvalue(), members)
        atlas._open_archive(buffer.getvalue())
        self.assertEqual(parallel, [atlas._measure(m) for m in members])
        self.assertIsNone(parallel[7][1])
        self.assertAlmostEqual(parallel[59][1]["signed_volume"], 60.0, places=9)

    def body(self, meshes: dict | None = None) -> dict:
        fixtures.write_candidate(self.folder, meshes)
        return {r["code"]: r for r in atlas.run(self.folder, CSV, "body")["checks"]}

    def test_whole_body_pairs(self):
        self.assertEqual((self.body()["G_PAIRS"]["status"], self.body()["G_PAIRS"]["pairs"]), ("PASS", 3))

    def test_whole_body_pair_with_exchanged_labels(self):
        meshes = fixtures.renal_meshes()
        a, b = meshes["FJ3145"], meshes["FJ3147"]
        meshes["FJ3145"], meshes["FJ3147"] = (*a[:2], b[2]), (*b[:2], a[2])
        record = self.body(meshes)["G_PAIRS"]
        self.assertEqual(record["status"], "FAIL")
        self.assertEqual(len(record["detail"]), 1)
        self.assertIn("left FJ3145 at X=-88.0", record["detail"][0])

    def test_reversal_near_the_midline_is_inconclusive(self):
        meshes = fixtures.renal_meshes()
        meshes["FJ3145"] = (*meshes["FJ3145"][:2], fixtures.box((-0.5, 0, 0), (10, 4, 4)))
        meshes["FJ3147"] = (*meshes["FJ3147"][:2], fixtures.box((0.5, 0, 0), (10, 4, 4)))
        record = self.body(meshes)["G_PAIRS"]
        self.assertEqual((record["status"], len(record["inconclusive"])), ("PASS", 1))

    def test_mirrored_copies_and_stated_volumes(self):
        solid = fixtures.box((40, 5, 6), (2, 3, 4))
        copy = Mesh([(-x, y, z) for x, y, z in solid.vertices], [f[::-1] for f in solid.faces])
        metrics = {"FJ10": audit_mesh(solid), "FJ10M": audit_mesh(copy)}
        fixtures.write_candidate(self.folder)
        audit = atlas.Audit()
        atlas.audit_pairs(audit, atlas.Candidate(self.folder), metrics)
        self.assertEqual({r["code"]: r["status"] for r in audit.records}["G_MIRROR"], "WARN")
        with zipfile.ZipFile(self.folder / atlas.ARCHIVE, "a") as archive:
            for fj, volume in (("FJ20", 0.024), ("FJ21", 0.030)):
                archive.writestr(f"x/{fj}.obj", f"# Volume(cm3): {volume}\n".encode() + fixtures.to_obj(fj, "FMA7203", fixtures.box((0, 0, 0), (2, 3, 4))))
        record = next(r for r in atlas.run(self.folder, CSV, "body")["checks"] if r["code"] == "G_VOLUME")
        self.assertEqual((record["compared"], record["within_0_1_percent"], record["over_5_percent"]), (2, 1, 1))

    def test_official_sources_from_a_separate_directory(self):
        fixtures.write_candidate(self.folder)
        sources = Path(self.dir.name) / "official"
        sources.mkdir()
        for name in (atlas.ARCHIVE, *atlas.TABLES):
            (self.folder / name).rename(sources / name)
        codes = {r["code"]: r["status"] for r in atlas.run(self.folder, CSV, sources=sources)["checks"]}
        self.assertEqual((codes["G_COVERAGE"], codes["T_ATLAS"], codes["L_BOUNDS"]), ("PASS", "PASS", "PASS"))

    def test_checksums(self):
        fixtures.write_candidate(self.folder)
        lines = [f"{atlas.digest(p.read_bytes())}  {p.name}" for p in sorted(self.folder.iterdir())]
        (self.folder / "SHA256SUMS").write_text("\n".join(lines) + "\n")
        self.assertEqual(self.failures(), set())
        (self.folder / "bindings.json").write_text((self.folder / "bindings.json").read_text() + " ")
        (self.folder / "stray.txt").write_text("x")
        self.assertEqual(self.failures(), {"R_CHECKSUM"})

    def test_bundled_inputs_are_read_without_extraction(self):
        fixtures.write_candidate(self.folder)
        with zipfile.ZipFile(self.folder / "BodyParts3D-IS-A-inputs.zip", "w") as bundle:
            for name in (atlas.ARCHIVE, *atlas.TABLES):
                bundle.write(self.folder / name, name)
                (self.folder / name).unlink()
        before = sorted(p.name for p in self.folder.iterdir())
        self.assertEqual(self.failures(), set())
        status = {r["code"]: r["status"] for r in self.result["checks"]}
        self.assertEqual((status["G_COVERAGE"], status["T_MAPPING"]), ("PASS", "PASS"))
        self.assertEqual(before, sorted(p.name for p in self.folder.iterdir()))

    def test_frame_mapping(self):
        self.assertEqual([atlas.frame_step(f, 240) for f in (1, 2, 16, 30)], [240, 8, 120, 232])
        for bad in ((0, 240), (31, 240), (1, 100)):
            with self.assertRaises(ValueError):
                atlas.frame_step(*bad)

    def test_exit_codes(self):
        fixtures.write_candidate(self.folder)
        out = Path(self.dir.name)
        self.assertEqual(atlas.main(["--candidate", str(self.folder), "--out", str(out / "a")]), 3)
        (self.folder / "renal.glb").write_bytes(b"broken")
        self.assertEqual(atlas.main(["--candidate", str(self.folder), "--out", str(out / "b")]), 1)
        self.assertEqual(atlas.main(["--candidate", str(out / "none"), "--out", str(out / "c")]), 2)

    def test_every_code_is_documented(self):
        fixtures.write_candidate(self.folder)
        self.failures()
        self.assertLessEqual({r["code"] for r in self.result["checks"]}, set(atlas.CODES))
        self.assertIn("解剖正确性", atlas.render(self.result))


@unittest.skipUnless(os.environ.get("HEALTHHUB_BPY"), "BLOCKED_TOOL: set HEALTHHUB_BPY to a Python with bpy")
class SceneInspection(unittest.TestCase):
    def inspect(self, fault: str) -> tuple[int, dict]:
        with tempfile.TemporaryDirectory() as d:
            python, scene, report = os.environ["HEALTHHUB_BPY"], Path(d) / "s.blend", Path(d) / "r.json"
            subprocess.run([python, str(HERE / "blend_fixture.py"), "--out", str(scene), "--fault", fault],
                           check=True, capture_output=True)
            done = subprocess.run([python, str(HERE / "blend_inspect.py"), "--blend", str(scene), "--csv", str(CSV),
                                   "--out", str(report)], capture_output=True, text=True)
            return done.returncode, json.loads(report.read_text(encoding="utf-8"))

    def test_clean_scene(self):
        status, report = self.inspect("none")
        self.assertEqual((status, report["problems"], report["samples"]), (0, [], 240))

    def test_every_scene_fault_is_detected(self):
        for fault in FAULTS[1:]:
            with self.subTest(fault=fault):
                status, report = self.inspect(fault)
                self.assertEqual((status, report["verdict"]), (1, "FAIL"))


if __name__ == "__main__":
    unittest.main()
