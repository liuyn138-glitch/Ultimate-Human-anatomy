"""Synthetic, explicitly non-anatomical assets for testing the atlas audit and viewer.

    python validation/fixtures.py --out build/claude/fixture-01

Shapes are boxes and straight prisms placed in the documented coordinate frame
(+X left, +Y posterior, +Z superior, millimetres). They carry the real FJ/FMA
identifiers only so that identity checks can be exercised. Every file is marked
fixture=true or SYNTHETIC FIXTURE; none of them represents human geometry.
"""

from __future__ import annotations

import argparse
import io
import json
import math
import struct
import sys
import zipfile
from pathlib import Path
from typing import Sequence

from mesh import Mesh, Vector

FIXTURE_NOTE = "SYNTHETIC FIXTURE. NOT HUMAN ANATOMY."


def box(center: Vector, size: Vector) -> Mesh:
    corners = [tuple(c + s * d / 2 for c, s, d in zip(center, (x, y, z), size))
               for z in (-1, 1) for y in (-1, 1) for x in (-1, 1)]
    quads = [(0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5)]
    faces = [t for a, b, c, d in quads for t in ((a, b, c), (a, c, d))]
    return Mesh(corners, faces)


def prism(start: Vector, end: Vector, radius: float, sides: int = 12) -> Mesh:
    """Closed straight prism with outward orientation."""
    axis = [b - a for a, b in zip(start, end)]
    length = math.sqrt(sum(c * c for c in axis))
    w = [c / length for c in axis]
    helper = (0.0, 0.0, 1.0) if abs(w[2]) < 0.9 else (1.0, 0.0, 0.0)
    u = [helper[1] * w[2] - helper[2] * w[1], helper[2] * w[0] - helper[0] * w[2], helper[0] * w[1] - helper[1] * w[0]]
    norm = math.sqrt(sum(c * c for c in u))
    u = [c / norm for c in u]
    v = [w[1] * u[2] - w[2] * u[1], w[2] * u[0] - w[0] * u[2], w[0] * u[1] - w[1] * u[0]]
    points = [tuple(p[i] + radius * (math.cos(t) * u[i] + math.sin(t) * v[i]) for i in range(3))
              for p in (start, end) for t in (2 * math.pi * k / sides for k in range(sides))]
    points += [tuple(start), tuple(end)]
    faces = []
    for k in range(sides):
        n = (k + 1) % sides
        faces += [(k, n, sides + n), (k, sides + n, sides + k), (2 * sides, n, k), (2 * sides + 1, sides + k, sides + n)]
    return Mesh(points, faces)


# FJ -> (FMA, role, synthetic shape). Placement follows the axis convention only.
def renal_meshes() -> dict[str, tuple[str, str, Mesh]]:
    return {
        "FJ1932": ("FMA3789", "abdominal_aorta", prism((8, 0, 980), (8, 0, 1160), 9)),
        "FJ3441": ("FMA10951", "inferior_vena_cava", prism((-20, -4, 980), (-20, -4, 1080), 11)),
        "FJ3659": ("FMA10951", "inferior_vena_cava", prism((-20, -4, 1080), (-20, -4, 1170), 11)),
        "FJ3145": ("FMA7205", "kidney_L", box((78, 12, 1090), (44, 34, 96))),
        "FJ3147": ("FMA7204", "kidney_R", box((-88, 12, 1070), (44, 34, 96))),
        "FJ2046": ("FMA14753", "renal_artery_L", prism((14, 4, 1096), (58, 10, 1096), 3.2)),
        "FJ2038": ("FMA14752", "renal_artery_R", prism((2, 6, 1078), (-68, 12, 1078), 3.2)),
        "FJ3477": ("FMA14336", "renal_vein_L", prism((58, -2, 1108), (24, -12, 1108), 4.4)),
        "FJ3478": ("FMA14336", "renal_vein_L", prism((24, -12, 1108), (-12, -10, 1108), 4.4)),
        "FJ3577": ("FMA14335", "renal_vein_R", prism((-68, 0, 1092), (-48, -2, 1092), 4.4)),
        "FJ3578": ("FMA14335", "renal_vein_R", prism((-48, -2, 1092), (-29, -4, 1092), 4.4)),
    }


NAMES = {
    "FMA3789": "abdominal aorta", "FMA10951": "inferior vena cava", "FMA7205": "left kidney",
    "FMA7204": "right kidney", "FMA14753": "left renal artery", "FMA14752": "right renal artery",
    "FMA14336": "left renal vein", "FMA14335": "right renal vein", "FMA7203": "kidney",
    "FMA14751": "renal artery", "FMA14334": "renal vein",
}
PARENTS = {"FMA7205": "FMA7203", "FMA7204": "FMA7203", "FMA14753": "FMA14751", "FMA14752": "FMA14751",
           "FMA14336": "FMA14334", "FMA14335": "FMA14334"}


def to_obj(fj: str, fma: str, mesh: Mesh) -> bytes:
    lines = [f"# {FIXTURE_NOTE}", f"# File ID: {fj}", f"# Concept ID: {fma}", f"# English name: {NAMES[fma]}"]
    lines += ["v " + " ".join(f"{c:.6f}" for c in v) for v in mesh.vertices]
    lines += ["f " + " ".join(str(i + 1) for i in face) for face in mesh.faces]
    return ("\n".join(lines) + "\n").encode()


def build_atlas(meshes: dict) -> dict:
    items = [{"fj": fj, "member": f"fixture/{fj}.obj", "name": NAMES[fma],
              "fma": sorted({fma, *([PARENTS[fma]] if fma in PARENTS else [])}), "role": role, "focus": fma}
             for fj, (fma, role, _) in sorted(meshes.items())]
    return {"schema": "healthhub.atlas.v1", "fixture": True, "mesh_count": len(items), "unmapped": [],
            "credit": FIXTURE_NOTE, "licence": "", "source_units": "mm", "axes": ["left", "posterior", "superior"],
            "concepts": NAMES, "isa_edges": [[p, c] for c, p in PARENTS.items()], "items": items}


def build_tables(meshes: dict) -> dict[str, str]:
    elements = ["concept id\tname\telement file id"]
    for fj, (fma, _, _) in sorted(meshes.items()):
        for concept in (fma, PARENTS.get(fma)):
            if concept:
                elements.append(f"{concept}\t{NAMES[concept]}\t{fj}")
    parts = ["concept id\trepresentation id\ten"] + [f"{k}\tBP{i}\t{v}" for i, (k, v) in enumerate(NAMES.items())]
    relations = ["parent id\tparent name\tchild id\tchild name"]
    relations += [f"{p}\t{NAMES[p]}\t{c}\t{NAMES[c]}" for c, p in PARENTS.items()]
    return {"isa_element_parts.txt": "\n".join(elements) + "\n", "isa_parts_list_e.txt": "\n".join(parts) + "\n",
            "isa_inclusion_relation_list.txt": "\n".join(relations) + "\n"}


def build_bindings(meshes: dict, steps: int = 240) -> dict:
    items = []
    for fj, (fma, role, _) in meshes.items():
        side = role[-1] if role[-2:] in ("_L", "_R") else None
        field = None if side is None else "qout_ml_s" if "vein" in role else "qin_ml_s"
        items.append({"fj": fj, "fma": fma, "role": role, "side": side, "field": field})
    return {"case": "left_rp_x2", "synthetic": True, "fps": 30, "period_s": 1, "clip_ml_s": [0, 18],
            "items": items, "steps": [steps if f == 0 else f * steps // 30 for f in range(30)]}


def flat_normals(mesh: Mesh) -> tuple[list[Vector], list[Vector]]:
    """Unindexed positions and unit normals, one triangle after another."""
    positions, normals = [], []
    for a, b, c in mesh.faces:
        p, q, r = (mesh.vertices[i] for i in (a, b, c))
        u, v = [y - x for x, y in zip(p, q)], [y - x for x, y in zip(p, r)]
        n = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
        size = math.sqrt(sum(k * k for k in n)) or 1.0
        positions += [p, q, r]
        normals += [tuple(k / size for k in n)] * 3
    return positions, normals


def write_glb(meshes: dict, extra_node: dict | None = None) -> bytes:
    """Metres, Y up: native (x, y, z) mm becomes (x, z, -y)/1000, a proper rotation."""
    colors = {"abdominal_aorta": (0.77, 0.05, 0.04, 1), "inferior_vena_cava": (0.03, 0.17, 0.49, 1)}
    binary = bytearray()
    document: dict = {"asset": {"version": "2.0", "generator": "validation/fixtures.py", "copyright": FIXTURE_NOTE},
                      "scene": 0, "scenes": [{"nodes": []}], "nodes": [], "meshes": [], "materials": [],
                      "accessors": [], "bufferViews": [], "buffers": []}

    def accessor(values: Sequence[Vector], with_bounds: bool) -> int:
        view = {"buffer": 0, "byteOffset": len(binary), "byteLength": 12 * len(values), "target": 34962}
        single = [struct.unpack("<3f", struct.pack("<3f", *v)) for v in values]
        for v in single:
            binary.extend(struct.pack("<3f", *v))
        document["bufferViews"].append(view)
        entry = {"bufferView": len(document["bufferViews"]) - 1, "componentType": 5126, "count": len(values), "type": "VEC3"}
        if with_bounds:
            entry["min"], entry["max"] = ([f(c) for c in zip(*single)] for f in (min, max))
        document["accessors"].append(entry)
        return len(document["accessors"]) - 1

    for fj, (fma, role, mesh) in meshes.items():
        turned = Mesh([(x / 1000, z / 1000, -y / 1000) for x, y, z in mesh.vertices], mesh.faces)
        positions, normals = flat_normals(turned)
        document["materials"].append({"name": f"Static {role}", "pbrMetallicRoughness": {
            "baseColorFactor": list(colors.get(role, (0.48, 0.12, 0.14, 1))), "metallicFactor": 0, "roughnessFactor": 0.73}})
        document["meshes"].append({"name": fj, "primitives": [{
            "attributes": {"POSITION": accessor(positions, True), "NORMAL": accessor(normals, False)},
            "material": len(document["materials"]) - 1}]})
        document["nodes"].append({"name": f"{fj} {role}", "mesh": len(document["meshes"]) - 1, "extras": {
            "hh_fj": fj, "hh_fma": fma, "hh_role": role, "hh_name": NAMES[fma]}})
    if extra_node:
        document["nodes"].append(extra_node)
    document["scenes"][0]["nodes"] = list(range(len(document["nodes"])))
    document["buffers"].append({"byteLength": len(binary)})
    text = json.dumps(document, separators=(",", ":")).encode()
    text += b" " * (-len(text) % 4)
    binary.extend(b"\0" * (-len(binary) % 4))
    size = 12 + 8 + len(text) + 8 + len(binary)
    return (struct.pack("<4sII", b"glTF", 2, size) + struct.pack("<I4s", len(text), b"JSON") + text
            + struct.pack("<I4s", len(binary), b"BIN\0") + bytes(binary))


def write_candidate(folder: Path, meshes: dict | None = None) -> Path:
    """A directory laid out like a published candidate, but synthetic."""
    meshes = renal_meshes() if meshes is None else meshes
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "atlas.json").write_text(json.dumps(build_atlas(meshes), ensure_ascii=False, indent=1), encoding="utf-8")
    (folder / "bindings.json").write_text(json.dumps(build_bindings(meshes)), encoding="utf-8")
    for name, text in build_tables(meshes).items():
        (folder / name).write_text(text, encoding="utf-8")
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for fj, (fma, _, mesh) in meshes.items():
            archive.writestr(f"fixture/{fj}.obj", to_obj(fj, fma, mesh))
    (folder / "isa_BP3D_4.0_obj_99.zip").write_bytes(buffer.getvalue())
    (folder / "renal.glb").write_bytes(write_glb(meshes))
    return folder


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Write a synthetic atlas candidate for tests.")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.out.exists() and any(args.out.iterdir()):
        print(f"ERROR: {args.out} is not empty", file=sys.stderr)
        return 2
    write_candidate(args.out)
    print(f"{FIXTURE_NOTE} -> {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
