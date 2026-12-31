"""Assemble a strictly enumerated research prerelease. No network calls and no publishing."""
from pathlib import Path, PurePosixPath
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED
import argparse
import json
import os
import re
import shutil
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from hh.atlas import CREDIT, LICENCE, sha
from tools.build_port_scene import check
from tools.privacy import scan
from tools.receipt import verify
from tools.port_views import VIEW_NAMES, public_png
from research.renal_lumen.ports import load, record, read
from research.renal_lumen.trunks import TARGETS, GUIDES, ROLES
from research.renal_lumen.surfaces import require

TAG="healthhub-renal-ports-v0.2.0-alpha.1"
PROJECT="https://github.com/liuyn138-glitch/Ultimate-Human-anatomy"
LUMEN=ROOT/"reports/codex/lumen"
SURFACES="HealthHub-Port-Surfaces.zip"
PROFILES="HealthHub-Port-Profiles.zip"
VIEWS="HealthHub-Port-Views.zip"
EVIDENCE="HealthHub-Port-Evidence.zip"
PAGE="HealthHub-Port-Review.html"
PLAIN={"renal-ports.blend","renal-ports.glb","renal-ports.png",PAGE}
ASSETS=PLAIN|{SURFACES,PROFILES,VIEWS,EVIDENCE,"batch.json","ATTRIBUTION.txt","SHA256SUMS"}
GEOMETRY={k+"-"+t+".vtp" for k in TARGETS for t in ("proxy","reference")}|{
          "ports.json","plane-tests.json","trim-tests.json","traces.json","study.json"}
FIELDS={k+"_"+r+".vtp" for k in TARGETS for r in ROLES}|{"profiles.json","fluxes.csv"}
REPORTS={"CROSS.md","PORTS.md","PROFILES.md","SCENE.md","REVIEW.md","VMR.md","CONTOURS.md",
         "body-cross.csv","body-cross.json","body-recheck.json","renal-cross.csv","renal-cross.json",
         "renal-recheck.json","ports.json","study.json","shift-tests.json","trim-tests.json","vtk-ports.json",
         "profiles.json","fluxes.csv","scene-check.json","render-comparison.json","browser.json",
         "port-review.png","renal-ports.png","contour-study.json","gap-study.json","vmr-ports.json"}
EVIDENCE_PATHS={"reports/codex/lumen/"+k for k in REPORTS}|{
    "reports/codex/sources.lock.json","research/renal_lumen/trunk-guides.json","research/renal_lumen/LICENSE.vmr",
    "research/renal_lumen/vmr.lock.json","research/renal_lumen/windows-py312.lock","examples/renal.csv"}
CONTENTS={SURFACES:GEOMETRY|{"trunk-guides.json"},PROFILES:FIELDS,VIEWS:VIEW_NAMES|{"views.json"},
          EVIDENCE:EVIDENCE_PATHS}


def git(*args):
    return subprocess.check_output(["git",*args],cwd=ROOT,text=True,encoding="utf-8").strip()


def source_guard(source):
    require(bool(re.fullmatch("[0-9a-f]{40}",source)) and git("rev-parse","HEAD")==source and
            git("status","--porcelain")=="","use the exact clean source commit")
    require(not git("replace","-l"),"unexpected Git object replacement")
    require(git("remote","get-url","origin").removesuffix(".git") in
            (PROJECT,PROJECT.replace("https://github.com/","git@github.com:")),"wrong repository")


def inventory(path):
    with ZipFile(path) as z:
        items=z.infolist()
        require(len({i.filename for i in items})==len(items) and path.name in CONTENTS and
                {i.filename for i in items}==CONTENTS[path.name]|{"ATTRIBUTION.txt"} and
                sum(i.file_size for i in items)<120*1024**2,"unexpected archive members")
        for i in items:
            name=i.filename
            require(all(k not in ("",".","..") for k in PurePosixPath(name).parts)
                    and not PurePosixPath(name).is_absolute() and "\\" not in name and ":" not in name
                    and not i.is_dir() and not i.flag_bits&1 and (i.external_attr>>28) in (0,8)
                    and 0<i.file_size<48*1024**2,"invalid member")
            yield name,z.read(i)


def evidence_bytes(src):
    if src.suffix==".png":
        return public_png(src)
    data=src.read_bytes()
    if src.suffix==".md" or src.name=="sources.lock.json":
        return data.replace(b"\r\n",b"\n")
    return data


def check_evidence(source):
    # Git status considers some CRLF changes clean. The published bytes must
    # agree with the exact blobs from the named commit in every checkout.
    for name in sorted(EVIDENCE_PATHS):
        expected=subprocess.check_output(["git","cat-file","blob",source+":"+name],cwd=ROOT)
        require(evidence_bytes(ROOT/name)==expected,"working tree differs from Git blob "+name)


def write_archive(destination,contents,credit):
    require(set(contents)==CONTENTS[destination.name],"archive scope")
    with ZipFile(destination,"x",compression=ZIP_DEFLATED,compresslevel=6) as z:
        for name,src in sorted({**contents,"ATTRIBUTION.txt":credit}.items()):
            require(src.is_file() and not src.is_symlink() and src.stat().st_size<48*1024**2,"unknown file")
            data=evidence_bytes(src)
            scan([data])
            item=ZipInfo(name,(2026,12,31,0,0,0))
            item.create_system=3
            item.external_attr=0o100644<<16
            z.writestr(item,data,compress_type=ZIP_DEFLATED,compresslevel=6)
    for name,data in inventory(destination):
        src=credit if name=="ATTRIBUTION.txt" else contents[name]
        require(data==evidence_bytes(src),"ZIP round trip")


def audit_input(ports,fields,studio,app,zstd):
    data,_=load(ports)
    for path,names in ((ports,GEOMETRY),(fields,FIELDS),(studio/"public-views",VIEW_NAMES|{"views.json"})):
        require({p.name for p in path.iterdir()}==names,"unknown or missing inputs")
    for name in ("ports.json","study.json","trim-tests.json"):
        require(sha(ports/name)==sha(LUMEN/name),"geometry batch")
    for name in ("profiles.json","fluxes.csv"):
        require(sha(fields/name)==sha(LUMEN/name),"profile batch")
    profile=read(LUMEN/"profiles.json")
    for port,info in profile["ports"].items():
        require(sha(fields/(port+".vtp"))==info["sha256"],"changed field")
    scene=check(studio,zstd,ports)
    require(scene==read(LUMEN/"scene-check.json") and
            sha(studio/"renal-ports.png")==sha(LUMEN/"renal-ports.png"),"scene batch")
    for name,digest in scene["views"]["sha256"].items():
        require(sha(studio/"public-views"/name)==digest,"changed render")
    require(sha(GUIDES)==data["source"]["guides_sha256"],"guide batch")
    page=read(LUMEN/"browser.json")
    key=sha(ports/"ports.json")
    require(sha(app)==page["html_sha256"] and
            all(r["ports_sha256"]==key for r in (page,profile,read(LUMEN/"vtk-ports.json"),
                                                read(LUMEN/"shift-tests.json"),read(LUMEN/"study.json"))) and
            page["external_requests"]==page["browser_errors"]==0 and len(page["tests"])==10,"app batch")
    scan([app.read_bytes()])
    return dict(ports_sha256=key,profiles_sha256=sha(fields/"profiles.json"),app_sha256=sha(app),
                input_archive_sha256=data["source"]["sha256"],blender=scene["build"]["blender"],
                scene_engine=scene["views"]["renderer"],scene_device=scene["views"]["device"],
                chromium=page["chromium"],numpy=profile["numpy"],scipy=profile["scipy"],vtk=profile["vtk"])

def pack(a):
    source_guard(a.source)
    check_evidence(a.source)
    batch=audit_input(a.ports,a.fields,a.studio,a.app,a.zstd)
    dest=a.dest
    dest.mkdir(parents=True,exist_ok=False)
    batch.update(tag=TAG,source_commit=a.source,source_url=PROJECT+"/commit/"+a.source,
      status="research prerelease, independent anatomical review pending",
      scope="four disconnected 0.85-scale local hypotheses and eight trial ports",
      units="atlas and VTP in mm; GLB in metres with axes (X,Z,-Y)",
      signals="synthetic v0.1.0 RCR waveforms, scalar 2D Poisson profiles, no 3D velocity solution",
      caution="not for clinical use, no measured lumina or physiological boundaries")
    record(dest/"batch.json",batch)
    credit=dest/"ATTRIBUTION.txt"
    with credit.open("x",encoding="utf8",newline="\n") as fp:
        fp.write(CREDIT+"\nhttps://creativecommons.org/licenses/by/4.0/\n"+LICENCE+"\n"
            "https://dbarchive.biosciencedbc.jp/en/bodyparts3d/download.html\n"
            "IS-A 4.0 meshes, labels and metadata. HealthHub modifications include selecting local windows,\n"
            "clipping, synthetic 0.85 scaling, resampling, capping, color, orientation labels, calculated\n"
            "profiles, coordinate conversion for GLB, plots and 3D rendering. No endorsement implied.\n"
            "Research preview. Eight candidate caps are pending independent anatomical review.\n"
            "Not patient data. No 3D fluid solution, clinical interpretation or treatment prediction.\n"
            "Reference dataset inputs are available separately with the stable v0.1.0 release.\n"
            "Three.js 0.188.0 copyright and MIT terms are included in the standalone HTML.\n"
            "Evidence references VMR with source links and license. No VMR meshes are redistributed.\n"
            "Source "+batch["source_url"]+"\n")
    for path,name in [(a.app,PAGE),(a.studio/"renal-ports.png","renal-ports.png"),
            (a.studio/"scene/renal-ports.blend","renal-ports.blend"),
            (a.studio/"scene/renal-ports.glb","renal-ports.glb")]:
        require(not path.is_symlink(),"symlink")
        shutil.copyfile(path,dest/name)
        require(sha(path)==sha(dest/name),"file changed while copying")
    write_archive(dest/SURFACES,{**{s:a.ports/s for s in GEOMETRY},"trunk-guides.json":GUIDES},credit)
    write_archive(dest/PROFILES,{s:a.fields/s for s in FIELDS},credit)
    write_archive(dest/VIEWS,{s:a.studio/"public-views"/s for s in CONTENTS[VIEWS]},credit)
    write_archive(dest/EVIDENCE,{s:ROOT/s for s in EVIDENCE_PATHS},credit)
    with (dest/"SHA256SUMS").open("x",encoding="ascii",newline="\n") as f:
        for name in sorted(ASSETS-{"SHA256SUMS"}):
            require(0<(dest/name).stat().st_size<2**31,"asset size")
            f.write(sha(dest/name)+"  "+name+"\n")
    scan([(dest/k).read_bytes() for k in ("batch.json","ATTRIBUTION.txt","SHA256SUMS")])
    require(set(verify(dest))==ASSETS,"release set")
    source_guard(a.source)
    print(TAG,len(ASSETS),"assets",sum(p.stat().st_size for p in dest.iterdir()),"bytes")
    print("SHA256SUMS",sha(dest/"SHA256SUMS"))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for key in ("ports","fields","studio","app","dest"):
        p.add_argument("--"+key,type=Path,required=True)
    p.add_argument("--source",required=True)
    p.add_argument("--zstd",type=Path,default=Path(os.getenv("ProgramFiles","."))/"Git/mingw64/bin/libzstd.dll")
    pack(p.parse_args())
