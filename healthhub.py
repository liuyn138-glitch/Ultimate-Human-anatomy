"""HealthHub local runner. No third-party Python dependencies."""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from hh.atlas import acquire, index, write_json
from hh.renal import simulate
from hh.experiments import experiment
from hh.systems import export_lookup

ROOT=Path(__file__).resolve().parent


def locate(explicit=None,fixture=False):
    selected=explicit or os.getenv("BLENDER_EXE")
    candidates=[selected] if selected else []
    if not selected:
        for env in ("ProgramW6432","ProgramFiles","LOCALAPPDATA"):
            base=os.environ.get(env)
            if base:
                for extra in ("","Programs"):
                    candidates.append(Path(base)/extra/"Blender Foundation/Blender 5.3/blender.exe")
        candidates += ["/Applications/Blender.app/Contents/MacOS/Blender",shutil.which("blender")]
    seen=[]
    for exe in candidates:
        if not exe:continue
        exe=Path(shutil.which(str(exe)) or exe).resolve()
        if not exe.is_file():continue
        s=subprocess.check_output([str(exe),"--version"],text=True,errors="replace",timeout=45)
        m=re.search(r"Blender (\d+)\.(\d+)(?:\.\d+)?",s)
        if not m:continue
        seen.append(m[0])
        if fixture or m.groups()==("5","3"):
            print("Blender:",m[0],flush=True)
            return str(exe)
    raise RuntimeError("Set BLENDER_EXE to Blender 5.3. Detected "+str(seen))


def new_folder(dest):
    dest=Path(dest).resolve()
    if dest.exists() and any(dest.iterdir()):
        raise FileExistsError(f"{dest} is not empty. Choose a fresh --out directory.")
    dest.mkdir(parents=True,exist_ok=True)
    return dest


def run_blender(exe,raw,out,scope,mode):
    cmd=[exe,"--background","--factory-startup","--disable-autoexec"]
    if mode=="verify":cmd.append(str(out/(scope+".blend")))
    cmd += ["--python-exit-code","1","--python",str(ROOT/"hh/blender_scene.py"),"--",
            mode,str(raw),str(out),scope]
    subprocess.run(cmd,check=True)


def scenes(exe,raw,out,atlas,scope,verify_only=False):
    for target in (("renal","body") if scope=="all" else (scope,)):
        if not verify_only:
            run_blender(exe,raw,out,target,"build")
        run_blender(exe,raw,out,target,"verify")
        check=json.loads((out/(target+"_verified.json")).read_text(encoding="utf-8"))
        if check["fixture"]!=atlas["fixture"]: raise RuntimeError("fixture flag mismatch")
        print("Reloaded",target,check["count"],"objects",flush=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command",choices=("probe","demo","fetch","index","run","verify"))
    parser.add_argument("--raw",type=Path,default=ROOT/"data/raw")
    parser.add_argument("--archive",type=Path,help="Existing official IS-A ZIP, copied locally")
    parser.add_argument("--offline",action="store_true",help="Never download files")
    parser.add_argument("--blender",help="Full path to the 5.3 executable")
    parser.add_argument("--scope",choices=("all","renal","body"),default="all")
    parser.add_argument("--out",type=Path,help="New output directory; verify uses an existing one")
    a=parser.parse_args()
    if a.command=="probe":
        print("Python",sys.version.split()[0]); locate(a.blender);return
    out=(a.out or ROOT/"build"/a.command).resolve()
    if a.command=="demo":
        simulate(new_folder(out));experiment(out);print("Synthetic results:",out);return
    raw=a.raw.resolve()
    if a.command=="verify":
        atlas=json.loads((out/"atlas.json").read_text(encoding="utf-8"))
        if atlas["fixture"]:raise ValueError("use fixture harness for synthetic meshes")
        scenes(locate(a.blender),raw,out,atlas,a.scope,True)
        return
    lock=acquire(raw,a.archive,a.offline)
    if a.command=="fetch":print("Source cache verified");return
    atlas=index(raw)
    if a.command=="run":exe=locate(a.blender)
    new_folder(out)
    write_json(out/"atlas.json",atlas)
    write_json(out/"sources.lock.json",lock)
    export_lookup(atlas,out)
    print("FJ mesh count",atlas["mesh_count"],"unmapped",len(atlas["unmapped"]),flush=True)
    if a.command=="index":return
    simulate(out)
    experiment(out)
    scenes(exe,raw,out,atlas,a.scope)
    print("Verified local outputs:",out)


if __name__=="__main__":main()
