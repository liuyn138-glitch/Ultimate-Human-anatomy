"""Rebuild trial scenes in isolated processes, inspect them, render and scan for private paths."""
import argparse
import os
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from healthhub import locate
from hh.atlas import sha
from tools.privacy import scan,frames
from research.renal_lumen.ports import read,record,load
from research.renal_lumen.surfaces import require


def check(folder,libpath,port_input,rendered=True):
    scene=folder/"scene"
    inventory={key:read(scene/(key+".json")) for key in ("build","reopened","reimported")}
    build=inventory["build"]
    require(build["ports_sha256"]==sha(port_input/"ports.json") and
            build["blend_sha256"]==sha(scene/"renal-ports.blend") and
            inventory["reopened"]["glb_sha256"]==inventory["reimported"]["glb_sha256"]==
            sha(scene/"renal-ports.glb"),"scene batch mismatch")
    inventory["checked_bytes"]={name:scan(frames(scene/name,libpath))
                                for name in ("renal-ports.blend","renal-ports.glb")}
    if rendered:
        from tools.port_views import public_png
        desc=read(folder/"public-views/views.json")
        public_png(folder/"renal-ports.png")
        for r in desc["views"]:
            public_png(folder/"public-views"/r["image"])
        require(len(desc["views"])==10,"incomplete rendering")
        inventory["views"]=dict(renderer=desc["engine"],device=desc["device"],
                                sha256={r["image"]:r["sha256"] for r in desc["views"]})
        inventory["plate_sha256"]=sha(folder/"renal-ports.png")
    return inventory


def build(args):
    load(args.input)
    exe=locate(args.blender)
    root=args.out.resolve()
    root.mkdir(parents=True,exist_ok=False)
    scene=root/"scene"
    common=[exe,"--background","--factory-startup","--disable-autoexec","--python-exit-code","1"]
    params=[scene,args.input.resolve(),args.raw.resolve()]
    source=[scene/"renal-ports.blend"]
    tools=ROOT/"tools"
    for mode in ("build","export","import"):
        script="ports_reimport.py" if mode=="import" else "ports_scene.py"
        subprocess.run(common+(source if mode=="export" else [])+
                       ["--python",tools/script,"--",mode,*params],check=True)
    if args.render!="off":
        from tools.port_plate import plate
        views=root/"views"
        subprocess.run(common+source+["--python",tools/"ports_render.py","--",*params,views,args.render],
                       check=True)
        from tools.port_views import publish_views
        publish_views(views,root/"public-views")
        plate(args.input,root/"public-views",args.fonts,root/"renal-ports.png")
    record(root/"scene-check.json",check(root,args.zstd,args.input,args.render!="off"))
    print("Scene read-back, GLB comparison and private marker checks passed.")


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--raw",type=Path,default=ROOT/"data/raw")
    cli.add_argument("--input",type=Path,required=True)
    cli.add_argument("--out",type=Path,required=True)
    cli.add_argument("--blender")
    cli.add_argument("--render",choices=("off","cpu","optix"),default="cpu")
    cli.add_argument("--fonts",type=Path,default=Path(os.getenv("WINDIR","."))/"Fonts")
    cli.add_argument("--zstd",type=Path,default=Path(os.getenv("ProgramFiles","."))/
                     "Git/mingw64/bin/libzstd.dll")
    build(cli.parse_args())
