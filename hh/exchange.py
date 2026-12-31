"""Static GLB conversion in isolated Blender processes, with a separate import pass."""
import json
import struct
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from hh.atlas import CREDIT, sha, write_json
from hh.blender_scene import static_color
from hh.source_flags import source_props


def exchange_color(item):
    color = static_color(item)
    return (*color[:3], .065) if item["system"] == "Surface" else color


def export(path, items):
    if path.exists():
        raise FileExistsError(path)
    scene = bpy.context.scene
    for col in bpy.data.collections:
        col.hide_viewport = col.hide_render = False
    scene.unit_settings.system = "NONE"
    scene.unit_settings.scale_length = 1.
    materials = {}
    for obj in scene.objects:
        item = items[obj["hh_fj"]]
        color = exchange_color(item)
        if color not in materials:
            label = "Kidney" if (item["role"] or "").startswith("kidney") else item["system"]
            mat = bpy.data.materials.new("Static " + label)
            shader = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
            shader.inputs["Base Color"].default_value = color
            shader.inputs["Roughness"].default_value = .73
            shader.inputs["Alpha"].default_value = color[3]
            mat.diffuse_color = color
            mat.roughness = .73
            materials[color] = mat
        obj.data.materials.clear()
        obj.data.materials.append(materials[color])
        obj.data.transform(Matrix.Scale(.001,4))
        obj.data.update()
    bpy.context.view_layer.update()
    if "FINISHED" not in bpy.ops.export_scene.gltf(
            filepath=str(path), export_format="GLB", export_yup=True,
            export_animations=False, export_extras=True, export_cameras=False,
            export_lights=False, export_texcoords=False, export_normals=True,
            export_materials="EXPORT", export_copyright=CREDIT+
            " | https://creativecommons.org/licenses/by/4.0/ | HealthHub: labels, colors, mm to m, Y up."):
        raise ValueError("GLB export failed")


def gltf_check(path, reference, items):
    with path.open("rb") as f:
        magic, version, size, length, kind = struct.unpack("<4sIII4s", f.read(20))
        if (magic, version, size, kind) != (b"glTF", 2, path.stat().st_size, b"JSON"):
            raise ValueError("unexpected GLB header")
        doc = json.loads(f.read(length))
    if (doc.get("animations") or doc.get("images") or doc.get("textures") or
            any("uri" in b for b in doc["buffers"]) or CREDIT not in doc["asset"]["copyright"]):
        raise ValueError("static, self-contained, credited data required")
    ids = set()
    worst = 0.
    for node in doc["nodes"]:
        fj = node["extras"]["hh_fj"]
        if (fj in ids or not node["name"].startswith(fj+" ") or
                node["extras"]["hh_fma"] != ",".join(items[fj]["fma"]) or
                any(node["extras"].get(k) != v for k,v in source_props(items[fj]).items()) or
                node["extras"].get("hh_zh", "") != items[fj].get("zh", "") or
                any(k in node for k in ("matrix","scale","rotation","translation","children"))):
            raise ValueError("unexpected ID, hierarchy or transform "+fj)
        ids.add(fj)
        primitive, = doc["meshes"][node["mesh"]]["primitives"]
        position = doc["accessors"][primitive["attributes"]["POSITION"]]
        lo, hi = reference[fj]["bounds"]
        expected = np.array([[lo[0], lo[2], -hi[1]], [hi[0], hi[2], -lo[1]]])
        actual = np.array([position["min"],position["max"]])*1000
        worst = max(worst, float(np.abs(expected-actual).max()))
        material = doc["materials"][primitive["material"]]
        if items[fj]["system"] == "Surface" and material.get("alphaMode") != "BLEND":
            raise ValueError("surface would obscure inner layers")
        mat = material["pbrMetallicRoughness"]
        if not np.allclose(mat["baseColorFactor"], exchange_color(items[fj]), atol=1.e-6):
            raise ValueError("wrong static color "+fj)
    if ids != set(reference) or len(doc["meshes"]) != len(ids) or not worst < .001:
        raise ValueError(f"GLB inventory or coordinate mismatch, {worst} mm")
    return worst


def reimport(path, reference, items):
    raw_error = gltf_check(path, reference, items)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    if "FINISHED" not in bpy.ops.import_scene.gltf(filepath=str(path), merge_vertices=False):
        raise ValueError("GLB import failed")
    errors = {}
    faces = 0
    for obj in bpy.context.scene.objects:
        fj = obj["hh_fj"]
        if (obj.type!="MESH" or not obj.name.startswith(fj+" ") or fj in errors or
                obj["hh_fma"]!=",".join(items[fj]["fma"]) or
                any(obj.get(k) != v for k,v in source_props(items[fj]).items()) or
                obj.matrix_world.to_3x3().determinant() <= 0 or
                len(obj.data.polygons)!=reference[fj]["faces"]):
            raise ValueError("GLB reimport signature "+fj)
        faces += len(obj.data.polygons)
        coords = np.empty(3*len(obj.data.vertices), dtype=np.float32)
        obj.data.vertices.foreach_get("co", coords)
        xyz = coords.reshape(-1,3).astype(float)
        mat = np.array(obj.matrix_world)
        xyz = (xyz @ mat[:3,:3].T + mat[:3,3])*1000
        box = np.stack([xyz.min(axis=0),xyz.max(axis=0)])
        distance = float(np.abs(box-reference[fj]["bounds"]).max())
        if not distance < .001:
            raise ValueError(f"reimport position {fj} {distance}")
        errors[fj] = distance
    if set(errors)!=set(reference):
        raise ValueError("missing GLB parts")
    write_json(path.with_name(path.stem+"_glb_verified.json"),
               dict(blender=bpy.app.version_string, count=len(errors), faces=faces,
                    max_accessor_error_mm=raw_error, max_reimport_error_mm=max(errors.values()),
                    proper_rotation=True, reimport_bound_errors_mm=errors, static_materials=True,
                    glb_sha256=sha(path), blend_sha256=sha(path.with_suffix(".blend"))))


if __name__ == "__main__":
    mode, folder, scope = sys.argv[sys.argv.index("--")+1:]
    folder = Path(folder)
    items = {i["fj"]: i for i in json.loads((folder/"atlas.json").read_text(encoding="utf8"))["items"]}
    file = folder/(scope+".glb")
    if mode == "export":
        export(file, items)
    elif mode == "import":
        reimport(file, json.loads((folder/(scope+"_geometry.json")).read_text()), items)
    else:
        raise ValueError(mode)
