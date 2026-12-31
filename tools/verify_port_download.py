"""Check an exact port batch against a trusted manifest, then replay the geometry checks."""
import argparse
from pathlib import Path
import shutil
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.bundle_ports import (ASSETS, CONTENTS, SURFACES, PROFILES, EVIDENCE, VIEWS, TAG,
                                LUMEN, PAGE, inventory, evidence_bytes)
from tools.receipt import verify
from tools.port_views import public_png
from research.renal_lumen.ports import read,load,record
from research.renal_lumen.surfaces import require
from hh.atlas import sha
from healthhub import locate


def check_files(folder,source,manifest,scratch):
    require(sha(folder/"SHA256SUMS")==manifest and set(verify(folder))==ASSETS,"untrusted assets")
    batch=read(folder/"batch.json")
    scene=read(LUMEN/"scene-check.json")
    require(batch["tag"]==TAG and batch["source_commit"]==source and
            sha(folder/PAGE)==read(LUMEN/"browser.json")["html_sha256"] and
            sha(folder/"renal-ports.blend")==scene["build"]["blend_sha256"] and
            sha(folder/"renal-ports.glb")==scene["reimported"]["glb_sha256"] and
            sha(folder/"renal-ports.png")==scene["plate_sha256"],"batch identity")
    scratch.mkdir(parents=True,exist_ok=False)
    count=0
    for name in sorted(CONTENTS):
        for key,data in inventory(folder/name):
            count+=1
            if key=="ATTRIBUTION.txt":
                require(data==(folder/key).read_bytes(),"credit mismatch")
            elif name==EVIDENCE:
                require(data==evidence_bytes(ROOT/key),"changed reference evidence")
            else:
                target=scratch/{SURFACES:"ports",PROFILES:"fields",VIEWS:"views"}[name]/key
                target.parent.mkdir(parents=True,exist_ok=True)
                with target.open("xb") as f:
                    f.write(data)
                if target.suffix==".png":
                    public_png(target)
    ports=scratch/"ports"
    fields=scratch/"fields"
    views=scratch/"views"
    data,meshes=load(ports)
    require(sha(ports/"ports.json")==batch["ports_sha256"]==sha(LUMEN/"ports.json")
            and sha(ports/"trunk-guides.json")==data["source"]["guides_sha256"],"source mismatch")
    for f in ("study.json","trim-tests.json"):
        require(sha(ports/f)==sha(LUMEN/f),"study mismatch")
    metrics=read(fields/"profiles.json")
    require(sha(fields/"profiles.json")==batch["profiles_sha256"]==sha(LUMEN/"profiles.json")
            and sha(fields/"fluxes.csv")==metrics["table_sha256"],"flux mismatch")
    for r in read(views/"views.json")["views"]:
        require(r["image"] in scene["views"]["sha256"] and
                sha(views/r["image"])==r["sha256"]==scene["views"]["sha256"][r["image"]],"view mismatch")
    from tools.pack_port_ui import display_profile
    for s in data["segments"]:
        for p in s["ports"]:
            name=p["port_id"]
            display_profile(fields/(name+".vtp"),p,metrics["ports"][name],meshes[s["id"],"proxy"][0])
    return dict(tag=TAG,source_commit=source,manifest_sha256=manifest,files=len(ASSETS),zip_members=count,
                static_views=10,tagged_surfaces=8,unit_profiles=8)


def inspect(args):
    folder,scratch=args.assets.resolve(),args.out.resolve()
    summary=check_files(folder,args.source,args.manifest,scratch)
    from tools.reopen_ports import verify as vtk_check
    vtk=vtk_check(scratch/"ports",args.raw)
    require(vtk==read(LUMEN/"vtk-ports.json"),"VTK run differs from pinned environment")
    summary["vtk"]=vtk["vtk"]
    summary["sections_recut"]=sum(s["original_stations"]+s["perturbed_planes"] for s in vtk["segments"])
    if args.blender_check:
        exe=locate(args.blender)
        common=[exe,"--background","--factory-startup","--disable-autoexec","--python-exit-code","1"]
        out=scratch/"scene"
        out.mkdir()
        src=out/"renal-ports.blend"
        shutil.copyfile(folder/src.name,src)
        tail=[out,scratch/"ports",args.raw.resolve()]
        subprocess.run(common+[src,"--python",ROOT/"tools/ports_scene.py","--","export",*tail],check=True)
        glb="renal-ports.glb"
        require(sha(out/glb)==sha(folder/glb),"re-export bytes differ")
        # Import the actual download in a separate process and directory.
        back=scratch/"import"
        back.mkdir()
        shutil.copyfile(folder/glb,back/glb)
        subprocess.run(common+["--python",ROOT/"tools/ports_reimport.py","--","import",
                                back,*tail[1:]],check=True)
        saved=read(LUMEN/"scene-check.json")
        require(read(out/"reopened.json")==saved["reopened"] and
                read(back/"reimported.json")==saved["reimported"],"Blender result changed")
        summary.update(blender=saved["build"]["blender"],blend_meshes=saved["reopened"]["meshes"],
                       glb_meshes=saved["reimported"]["meshes"],reexport_matches=True)
    record(scratch/"replay.json",summary)
    print(summary)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--assets",type=Path,required=True)
    p.add_argument("--raw",type=Path,default=ROOT/"data/raw")
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--source",required=True)
    p.add_argument("--manifest",required=True,help="trusted SHA256SUMS digest, obtained independently")
    p.add_argument("--blender-check",action="store_true")
    p.add_argument("--blender")
    inspect(p.parse_args())
