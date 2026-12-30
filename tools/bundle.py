"""Stage only allowlisted files for a reviewed GitHub Release. Does not publish."""
import argparse
import json
import shutil
import sys
import zipfile
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from healthhub import ROOT, new_folder
from hh.atlas import CREDIT, LICENCE, FILES, EXPECTED, ROI, sha


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def package(raw,build,dest):
    obj=read(build/"atlas.json")
    if obj.get("fixture") is not False or obj.get("mesh_count")!=EXPECTED:
        raise ValueError("only complete, non-fixture builds may be staged")
    if not read(build/"summary.json").get("synthetic"):
        raise ValueError("only synthetic runs are permitted")
    if obj["unmapped"]:
        raise ValueError("resolve unmapped FJ records before release")
    lock=read(build/"sources.lock.json")
    for name in FILES:
        if sha(raw/name)!=lock[name]["sha256"]:
            raise ValueError("changed source: "+name)
    assets=["atlas.json","sources.lock.json","summary.json","renal.csv"]
    for scope,n in (("renal",len(ROI)),("body",EXPECTED)):
        log=read(build/(scope+"_verified.json"))
        info=read(build/(scope+"_build.json"))
        if (log["count"]!=n or log["fixture"] or info["fixture"] or
            not log["blender"].startswith("5.3.") or info["mesh_validation_changed"]):
            raise ValueError("review mesh validation records and tool version for "+scope)
        if scope=="renal" and log["frames_checked"]!=30:raise ValueError("missing animation check")
        if sha(build/(scope+".blend"))!=log["blend_sha256"]:
            raise ValueError("the scene file changed since reloading: "+scope)
        assets += [scope+".blend",scope+"_build.json",scope+"_verified.json"]
    for name in assets:
        p=build/name
        if p.is_symlink() or not p.is_file(): raise ValueError("check source "+name)
    dest=new_folder(dest)
    notice=CREDIT+"\nhttps://creativecommons.org/licenses/by/4.0/\n"+LICENCE+"""
LSDB IS-A 4.0 meshes. The source ZIP is unchanged. HealthHub groups meshes by ID
and adds labels and synthetic 0D signals. No patient measurements. No clinical use.
"""
    (dest/"ATTRIBUTION.txt").write_text(notice,encoding="utf-8")
    for scope in ("body","renal"):
        shutil.copyfile(build/(scope+".blend"),dest/(scope+".blend"))
    with zipfile.ZipFile(dest/"BodyParts3D-IS-A-inputs.zip","w",zipfile.ZIP_STORED,allowZip64=True) as z:
        for name in FILES:z.write(raw/name,name)
        z.writestr("ATTRIBUTION.txt",notice)
        z.write(build/"sources.lock.json","sources.lock.json")
    with zipfile.ZipFile(dest/"HealthHub-reports.zip","w",zipfile.ZIP_DEFLATED) as z:
        for name in assets:
            if not name.endswith(".blend"):z.write(build/name,name)
        z.writestr("ATTRIBUTION.txt",notice)
    files=sorted(dest.iterdir())
    if any(p.stat().st_size>=2*1024**3 for p in files):
        raise ValueError("asset exceeds GitHub release limit. Split, document reassembly and re-hash.")
    (dest/"SHA256SUMS").write_text("".join(sha(p)+"  "+p.name+"\n" for p in files),encoding="ascii")
    print("Staged core assets for inspection. Add reviewed extra outputs and refresh SHA256SUMS before upload.")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--raw",type=Path,default=ROOT/"data/raw")
    p.add_argument("--build",type=Path,default=ROOT/"build/run")
    p.add_argument("--dest",type=Path,default=ROOT/"dist/v0.1")
    a=p.parse_args()
    package(a.raw,a.build,a.dest)
