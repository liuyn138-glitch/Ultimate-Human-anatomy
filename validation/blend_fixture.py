"""Write a synthetic animated .blend scene, optionally with one injected fault.

Needs bpy. Used only to test blend_inspect.py; contains boxes and prisms, not
human geometry.

    python validation/blend_fixture.py --out scene.blend --fault none
"""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from atlas_check import CONTRACT, frame_step  # noqa: E402
from blend_inspect import ramp  # noqa: E402
from fixtures import renal_meshes  # noqa: E402

FAULTS = ("none", "swapped_sides", "aorta_flow", "second_vein_static", "frame_offset", "inflow_on_vein",
          "mirrored", "missing_part", "wrong_color", "startup_script", "driver")


def build(out: Path, csv_path: Path, fault: str) -> None:
    import bpy
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.frame_start, scene.frame_end, scene.render.fps = 1, 30, 30
    with open(csv_path, encoding="utf-8", newline="") as handle:
        wave = {(r["side"], int(r["step"])): r for r in csv.DictReader(handle) if r["case"] == "left_rp_x2"}
    materials = {}

    def animated(name: str, side: str, column: str):
        material = bpy.data.materials.new(name)
        for frame in range(1, 32):
            shown = (frame - 1) % 30 + 1
            step = frame_step(shown % 30 + 1 if fault == "frame_offset" else shown, 240)
            flow = float(wave[(side, step)][column])
            material["hh_flow_ml_s"] = flow
            material.keyframe_insert(data_path='["hh_flow_ml_s"]', frame=frame)
            red, green, blue = ramp(flow)
            material.diffuse_color = (blue, green, red, 1) if fault == "wrong_color" else (red, green, blue, 1)
            material.keyframe_insert(data_path="diffuse_color", frame=frame)
        return material

    for fj, (fma, role, shape) in renal_meshes().items():
        if fault == "missing_part" and fj == "FJ3478":
            continue
        _, _, side, column = CONTRACT[role]
        if role not in materials:
            if fault == "aorta_flow" and role == "abdominal_aorta":
                side, column = "L", "qin_ml_s"
            if side and fault == "swapped_sides":
                side = {"L": "R", "R": "L"}[side]
            if column and fault == "inflow_on_vein":
                column = "qin_ml_s"
            materials[role] = animated(role, side, column) if column else bpy.data.materials.new(role)
        mesh = bpy.data.meshes.new(fj)
        mesh.from_pydata(shape.vertices, [], shape.faces)
        material = materials[role]
        if fault == "second_vein_static" and fj == "FJ3478":
            material = bpy.data.materials.new("static vein")
        mesh.materials.append(material)
        obj = bpy.data.objects.new(f"{fj} {role}", mesh)
        obj["hh_fj"], obj["hh_fma"], obj["hh_role"] = fj, fma, role
        if fault == "mirrored" and fj == "FJ3145":
            obj.scale = (-1, 1, 1)
        scene.collection.objects.link(obj)
    if fault == "startup_script":
        text = bpy.data.texts.new("startup.py")
        text.write("raise SystemExit('embedded script was executed')\n")
        text.use_module = True
    if fault == "driver":
        curve = bpy.data.objects["FJ1932 abdominal_aorta"].driver_add("location", 0)
        curve.driver.expression = "frame * 0"
    bpy.ops.wm.save_as_mainfile(filepath=str(out.resolve()), compress=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Synthetic .blend fixture for blend_inspect.py.")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--csv", type=Path, default=Path(__file__).resolve().parent.parent / "examples" / "renal.csv")
    parser.add_argument("--fault", choices=FAULTS, default="none")
    options = parser.parse_args()
    build(options.out, options.csv, options.fault)
