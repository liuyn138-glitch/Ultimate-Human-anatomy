"""Stage only allowlisted files for a reviewed GitHub Release. Does not publish."""
import argparse
import json
import re
import subprocess
import shutil
import sys
import zipfile
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from healthhub import ROOT, new_folder
from hh.atlas import CREDIT, LICENCE, FILES, EXPECTED, ROI, sha, write_json, index
from hh.experiments import validate_wave
from tools.receipt import verify
from tools.privacy import scan


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def extras(raw, build, obj, source):
    if not re.fullmatch(r"[0-9a-f]{40}", source):
        raise ValueError("supply the exact production commit")
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    if head != source or subprocess.check_output(["git","status","--porcelain"], cwd=ROOT):
        raise ValueError("package from a clean checked-out source commit")
    pinned = read(ROOT/"reports/codex/sources.lock.json")
    if any(sha(raw/k)!=pinned[k]["sha256"] for k in FILES):
        raise ValueError("review source drift before packaging")
    if obj != json.loads(json.dumps(index(raw))):
        raise ValueError("atlas changed after indexing")
    validate_wave(build)
    more = ["experiments.json","bindings.json","frames.json","source_audit.json","organs.csv",
            "coordinates.json","privacy.json","renal.svg"]
    checks = read(build/"privacy.json")
    if checks["marker_hits"] != 0:
        raise ValueError("privacy review required")
    for scope,n in (("body",EXPECTED),("renal",len(ROI))):
        check = read(build/(scope+"_glb_verified.json"))
        blend = read(build/(scope+"_verified.json"))
        info = read(build/(scope+"_build.json"))
        if (check["count"] != n or check["faces"]!=blend["faces"] or not info["units_verified"]
                or not check["proper_rotation"] or not check["static_materials"]
                or check["max_reimport_error_mm"]>=.001 or check["max_accessor_error_mm"]>=.001
                or sha(build/(scope+"_geometry.json"))!=info["geometry_sha256"]):
            raise ValueError("geometry audit failed for "+scope)
        for suffix in ("glb","blend"):
            name = scope+"."+suffix
            if (sha(build/name)!=check[suffix+"_sha256"] or
                    checks["files"][name]["sha256"]!=check[suffix+"_sha256"]):
                raise ValueError("stale scan or GLB "+scope)
        more.extend(scope+suffix for suffix in
                    [".glb","_geometry.json","_glb_verified.json","_renders.json"])
    body, renal = [read(build/(k+"_geometry.json")) for k in ("body","renal")]
    if set(renal)!=set(ROI) or any(body[k]!=v for k,v in renal.items()):
        raise ValueError("renal region is inconsistent with body")
    if read(build/"body_verified.json")["geometry_checked"]!=EXPECTED:
        raise ValueError("missing geometry verification")
    if len(read(build/"frames.json"))!=248 or not read(build/"renal_verified.json")["closing_key_checked"]:
        raise ValueError("frame evidence incomplete")
    for field in ["renal.csv","summary.json","experiments.json","bindings.json","renal.svg"]:
        if (build/field).read_text(encoding="utf-8")!=(ROOT/"examples"/field).read_text(encoding="utf-8"):
            raise ValueError("public examples differ "+field)
    views = ["front","back","skeleton","muscle","arteries","veins","neural","organs",
             "region","kidneys","vessels"]+[f"f{i:02d}" for i in range(1,31)]
    raw_sums = {v["name"]:v["raw_sha256"] for sc in ("body","renal")
                for v in read(build/(sc+"_renders.json"))}
    for view in views:
        path = "raw_views/"+view+".png"
        if sha(build/path)!=raw_sums[view]:
            raise ValueError("view changed "+view)
        more.append(path)
    plates = ["body","front","back","locomotor","vascular","systems","renal",
              "flow-01","flow-08","flow-16","flow-23"]
    manifest = read(build/"plates/plates.json")
    if manifest["frames"]!=30 or manifest["rendered_samples"]!=240 or manifest["period_ms"]!=1000:
        raise ValueError("incomplete playback")
    for f in [k+".png" for k in plates]+["renal-cycle.webp"]:
        if manifest["checksums"][f]!=sha(build/"plates"/f):
            raise ValueError("plate changed "+f)
        more.append("plates/"+f)
    return more+["plates/plates.json"]


def package(raw,build,dest,source=None):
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
    if source:
        assets += extras(raw,build,obj,source)
    for name in assets:
        p=build/name
        if p.is_symlink() or not p.is_file(): raise ValueError("check source "+name)
    dest=new_folder(dest)
    notice=CREDIT+"\nhttps://creativecommons.org/licenses/by/4.0/\n"+LICENCE+"""
https://dbarchive.biosciencedbc.jp/en/bodyparts3d/download.html
LSDB IS-A 4.0 meshes and three tables, unchanged in the inputs archive.
HealthHub groups meshes by ID and adds labels, material colors, 0D signals,
orthographic projections and a rotation and metric scaling for glTF.
Synthetic experiments only. No patient measurements. No clinical use.
"""
    if source:
        notice += "Source https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/commit/"+source+"\n"
    (dest/"ATTRIBUTION.txt").write_text(notice,encoding="utf-8")
    for scope in ("body","renal"):
        shutil.copyfile(build/(scope+".blend"),dest/(scope+".blend"))
    with zipfile.ZipFile(dest/"BodyParts3D-IS-A-inputs.zip","w",zipfile.ZIP_STORED,allowZip64=True) as z:
        for name in FILES:z.write(raw/name,name)
        z.writestr("ATTRIBUTION.txt",notice)
        z.write(build/"sources.lock.json","sources.lock.json")
    with zipfile.ZipFile(dest/"HealthHub-reports.zip","w",zipfile.ZIP_DEFLATED) as z:
        for name in assets:
            if not name.endswith((".blend",".glb")) and "/" not in name:
                scan([(build/name).read_bytes()])
                z.write(build/name,name)
        if source:
            for record in ["RUN.md","tests.txt"]:
                file = ROOT/"reports"/"codex"/record
                scan([file.read_bytes()])
                z.write(file,record)
        z.writestr("ATTRIBUTION.txt",notice)
    if source:
        for path in ["body.glb","renal.glb","plates/renal-cycle.webp"]:
            shutil.copyfile(build/path,dest/Path(path).name)
        with zipfile.ZipFile(dest/"HealthHub-atlas.zip","w",zipfile.ZIP_STORED) as z:
            for name in assets:
                if "/" in name and not name.endswith(".webp"):
                    z.write(build/name,name)
            z.writestr("ATTRIBUTION.txt",notice)
            z.write(build/"plates/renal-cycle.webp","plates/renal-cycle.webp")
        with zipfile.ZipFile(dest/"HealthHub-evidence.zip","w",zipfile.ZIP_DEFLATED) as z:
            for name in assets:
                if "/" not in name and not name.endswith(".blend") and name!="body.glb":
                    z.write(build/name,name)
            for name in FILES[1:]:
                z.write(raw/name,"metadata/"+name)
            z.write(ROOT/"reports/codex/tests.txt","tests.txt")
            z.write(ROOT/"reports/codex/RUN.md","RUN.md")
            z.writestr("ATTRIBUTION.txt",notice)
        write_json(dest/"build.json",dict(source_commit=source,
            tag="healthhub-v0.1-rc-"+source[:10], synthetic=True, fixture=False,
            independent_review="pending", blender=read(build/"body_build.json")["blender"],
            files={p.name:dict(bytes=p.stat().st_size,sha256=sha(p)) for p in dest.iterdir()}))
    files=sorted(dest.iterdir())
    if any(p.stat().st_size>=2*1024**3 for p in files):
        raise ValueError("asset exceeds GitHub release limit. Split, document reassembly and re-hash.")
    (dest/"SHA256SUMS").write_text("".join(sha(p)+"  "+p.name+"\n" for p in files),encoding="ascii")
    verify(dest)
    print("Staged",len(files)+1,"assets for inspection.")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--raw",type=Path,default=ROOT/"data/raw")
    p.add_argument("--build",type=Path,default=ROOT/"build/run")
    p.add_argument("--dest",type=Path,default=ROOT/"dist/v0.1")
    p.add_argument("--source", help="Exact clean release commit. Include verified GLBs, plates and evidence.")
    a=p.parse_args()
    package(a.raw,a.build,a.dest,a.source)
