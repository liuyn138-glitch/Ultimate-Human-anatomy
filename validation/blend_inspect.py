"""Independent read-only inspection of a renal or body .blend scene.

Runs in a Python that provides bpy (pip install bpy==5.3.1 on CPython 3.13, or
Blender --background --disable-autoexec --python). It never saves the file,
never runs embedded scripts, and shares no code with hh/blender_scene.py.

    python validation/blend_inspect.py --blend renal.blend --csv examples/renal.csv \
        --scope renal --out build/claude/scene-01.json
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from atlas_check import CONTRACT, ROLE_OF, frame_step, side_problems  # noqa: E402
from mesh import Mesh, audit_mesh  # noqa: E402

try:
    import bpy
except ImportError:
    bpy = None

FLOW_TOLERANCE = 1e-5   # mL/s; Blender stores animation values as float32
COLOR_TOLERANCE = 1e-5


def ramp(flow: float) -> tuple[float, float, float]:
    """Documented linear RGB scale, clipped to 0..18 mL/s."""
    u = min(1.0, max(0.0, flow / 18.0))
    return 0.04 + 0.88 * u, 0.30 + 0.35 * u, 0.68 - 0.51 * u


def world_bounds(obj) -> list[list[float]]:
    points = [obj.matrix_world @ v.co for v in obj.data.vertices]
    return [[min(p[i] for p in points) for i in range(3)], [max(p[i] for p in points) for i in range(3)]]


def surface(obj) -> dict:
    """Topology with and without merging vertices that share identical coordinates."""
    data = obj.data
    uses: dict[tuple[int, int], int] = {}
    for polygon in data.polygons:
        for edge in polygon.edge_keys:
            uses[edge] = uses.get(edge, 0) + 1
    metrics = audit_mesh(Mesh([tuple(v.co) for v in data.vertices], [tuple(p.vertices) for p in data.polygons]))
    return {
        "vertices_stored": len(data.vertices), "boundary_edges_stored": sum(n == 1 for n in uses.values()),
        **{f"{k}_welded": metrics[k] for k in ("welded_vertices", "boundary_edges", "nonmanifold_edges", "misoriented_edges",
                                               "components", "euler_characteristic", "closed", "signed_volume")},
    }


def inspect(blend: Path, csv_path: Path, scope: str, case: str = "left_rp_x2") -> dict:
    digest = hashlib.sha256(blend.read_bytes()).hexdigest()
    bpy.context.preferences.filepaths.use_scripts_auto_execute = False
    bpy.ops.wm.open_mainfile(filepath=str(blend.resolve()), load_ui=False, use_scripts=False)
    scene = bpy.context.scene
    problems: list[str] = []
    if bpy.context.preferences.filepaths.use_scripts_auto_execute:
        problems.append("script auto-execution is enabled")
    if bpy.data.libraries:
        problems.append("linked libraries: " + ", ".join(lib.filepath for lib in bpy.data.libraries))
    problems += [f"text block '{t.name}' is registered to run" for t in bpy.data.texts if t.use_module]
    drivers = [i.name for group in (bpy.data.objects, bpy.data.materials, bpy.data.meshes)
               for i in group if i.animation_data and i.animation_data.drivers]
    problems += [f"driver expression on '{name}'" for name in drivers]

    meshes = [o for o in scene.objects if o.type == "MESH"]
    by_fj: dict[str, list] = {}
    for obj in meshes:
        by_fj.setdefault(str(obj.get("hh_fj")), []).append(obj)
    problems += [f"{fj} appears {len(v)} times" for fj, v in by_fj.items() if len(v) > 1]
    problems += [f"{fj} missing" for fj in ROLE_OF if fj not in by_fj]
    if scope == "renal":
        problems += [f"unexpected object {fj}" for fj in by_fj if fj not in ROLE_OF]
    boxes, surfaces = {}, {}
    for fj, role in ROLE_OF.items():
        for obj in by_fj.get(fj, []):
            boxes[fj] = world_bounds(obj)
            surfaces[fj] = surface(obj)
            if obj.get("hh_role") != role or CONTRACT[role][0] not in str(obj.get("hh_fma", "")).split(","):
                problems.append(f"{fj}: role {obj.get('hh_role')!r}, FMA {obj.get('hh_fma')!r}; expected {role}")
            if obj.matrix_world.to_3x3().determinant() <= 0:
                problems.append(f"{fj}: mirrored or singular transform")
    fixture = bool(scene.get("hh_fixture", False))
    if not fixture:
        problems += side_problems(boxes)

    samples, worst_flow, worst_color = 0, 0.0, 0.0
    if scope == "renal":
        if (scene.frame_start, scene.frame_end, scene.render.fps, scene.render.fps_base) != (1, 30, 30, 1.0):
            problems.append("playback is not frames 1..30 at 30 fps")
        with open(csv_path, encoding="utf-8", newline="") as handle:
            wave = {(r["side"], int(r["step"])): r for r in csv.DictReader(handle) if r["case"] == case}
        steps = max(step for _, step in wave)
        bound = []
        for fj, role in ROLE_OF.items():
            for obj in by_fj.get(fj, []):
                slots = [s.material for s in obj.material_slots]
                if len(slots) != 1 or slots[0] is None or obj.active_material is not slots[0]:
                    problems.append(f"{fj}: expected exactly one material")
                    continue
                material, column = slots[0], CONTRACT[role][3]
                if column is None:
                    if "hh_flow_ml_s" in material or material.animation_data:
                        problems.append(f"{fj}: context vessel {role} carries a flow signal")
                elif "hh_flow_ml_s" not in material:
                    problems.append(f"{fj}: material '{material.name}' has no flow signal")
                else:
                    # Every object is followed, including both meshes of each vein.
                    bound.append((fj, material, CONTRACT[role][2], column))
        failures: dict[str, list[int]] = {}
        for frame in range(1, 31):
            scene.frame_set(frame)
            for fj, material, side, column in bound:
                target = float(wave[(side, frame_step(frame, steps))][column])
                got = float(material["hh_flow_ml_s"])
                color = max(abs(a - b) for a, b in zip(material.diffuse_color[:3], ramp(target)))
                worst_flow, worst_color = max(worst_flow, abs(got - target)), max(worst_color, color)
                samples += 1
                if abs(got - target) > FLOW_TOLERANCE or color > COLOR_TOLERANCE:
                    failures.setdefault(fj, []).append(frame)
        problems += [f"{fj}: flow or colour differs from the CSV in {len(frames)} frames, first {frames[0]}"
                     for fj, frames in failures.items()]
    if hashlib.sha256(blend.read_bytes()).hexdigest() != digest:
        problems.append("the scene file changed during inspection")
    return {
        "schema": "healthhub.claude.scene.v1", "scene": blend.name, "sha256": digest, "scope": scope,
        "blender": bpy.app.version_string, "fixture": fixture, "objects": len(meshes), "frames": 30 if samples else 0,
        "samples": samples, "max_flow_error_ml_s": worst_flow, "max_color_error": worst_color,
        "surfaces": surfaces, "problems": problems, "verdict": "FAIL" if problems else "PASS",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Independent inspection of a HealthHub .blend scene.")
    parser.add_argument("--blend", type=Path, required=True)
    parser.add_argument("--csv", type=Path, default=Path(__file__).resolve().parent.parent / "examples" / "renal.csv")
    parser.add_argument("--scope", choices=("renal", "body"), default="renal")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    if bpy is None:
        print("BLOCKED_TOOL: bpy is not importable in this interpreter", file=sys.stderr)
        return 3
    if args.out.exists():
        print(f"ERROR: {args.out} exists", file=sys.stderr)
        return 2
    result = inspect(args.blend, args.csv, args.scope)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{result['verdict']}: {result['objects']} objects, {result['samples']} samples, "
          f"max flow error {result['max_flow_error_ml_s']:.2e} mL/s, Blender {result['blender']}")
    for problem in result["problems"]:
        print("  " + problem)
    return 0 if result["verdict"] == "PASS" else 1


if __name__ == "__main__":
    arguments = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    sys.exit(main(arguments))
