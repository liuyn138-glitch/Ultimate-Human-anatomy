"""Run extra production passes without altering the saved scene or calling external services."""
import argparse
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from healthhub import ROOT, locate
from hh.atlas import sha, write_json


def run(exe, folder, scope, phases):
    report = json.loads((folder/(scope+"_verified.json")).read_text())
    blend = folder/(scope+".blend")
    if report["fixture"] or sha(blend) != report["blend_sha256"]:
        raise ValueError("verified production scene required")
    for phase in phases:
        cmd = [exe, "--background", "--factory-startup", "--disable-autoexec"]
        if phase != "import":
            cmd.append(str(blend))
        script = "render.py" if phase == "render" else "exchange.py"
        subprocess.run(cmd+["--python-exit-code","1","--python",str(ROOT/"hh"/script),
                            "--", phase, str(folder), scope], check=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--build", type=Path, required=True)
    p.add_argument("--scope", choices=["body","renal","all"], default="all")
    p.add_argument("--phase", choices=["glb","import","render","all"], default="all")
    p.add_argument("--blender")
    args = p.parse_args()
    out = args.build.resolve()
    exe = locate(args.blender)
    phases = {"all":["export","import","render"], "glb":["export","import"],
              "render":["render"], "import":["import"]}[args.phase]
    for target in (("renal","body") if args.scope == "all" else [args.scope]):
        run(exe, out, target, phases)
    write_json(out/"coordinates.json", dict(
        source="https://dbarchive.biosciencedbc.jp/data/bodyparts3d/LATEST/coordinate_system.png",
        native_to_blender="identity, 1 BU = 1 mm", axes=["left","posterior","superior"],
        front_camera="from -Y, image right = anatomical left", glb_units="m",
        native_mm_to_gltf_m=[[.001,0,0,0],[0,0,.001,0],[0,-.001,0,0],[0,0,0,1]],
        rotation_determinant=1, offset=[0,0,0],
        caveat="The mesh extends below Z=0. No recentering or normalization."))
