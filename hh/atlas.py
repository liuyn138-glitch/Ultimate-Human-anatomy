"""Acquire a pinned local copy of LSDB BodyParts3D IS-A 4.0 and index the FJ geometry."""
import csv
import hashlib
import json
import math
import re
import shutil
import time
import urllib.request
import zipfile
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit

BASE = "https://dbarchive.biosciencedbc.jp/data/bodyparts3d/LATEST/"
ARCHIVE = "isa_BP3D_4.0_obj_99.zip"
ELEMENTS = "isa_element_parts.txt"
PARTS = "isa_parts_list_e.txt"
RELATIONS = "isa_inclusion_relation_list.txt"
FILES = [ARCHIVE, ELEMENTS, PARTS, RELATIONS]
CREDIT = "BodyParts3D, © The Database Center for Life Science licensed under CC Attribution 4.0 International"
LICENCE = "https://dbarchive.biosciencedbc.jp/en/bodyparts3d/lic.html"
RENAL = {
    "FMA3789":  ("abdominal_aorta",    ["FJ1932"]),
    "FMA10951": ("inferior_vena_cava", ["FJ3441","FJ3659"]),
    "FMA7205":  ("kidney_L",          ["FJ3145"]),
    "FMA7204":  ("kidney_R",          ["FJ3147"]),
    "FMA14753": ("renal_artery_L",    ["FJ2046"]),
    "FMA14752": ("renal_artery_R",    ["FJ2038"]),
    "FMA14336": ("renal_vein_L",      ["FJ3477","FJ3478"]),
    "FMA14335": ("renal_vein_R",      ["FJ3577","FJ3578"]),
}
ROI = {fj:(fma,name) for fma,(name,ids) in RENAL.items() for fj in ids}
EXPECTED = 2234
MAX_OBJ = 128 * 1024**2


def write_json(path,obj):
    path = Path(path)
    temp = path.with_suffix(path.suffix+".part")
    temp.write_text(json.dumps(obj,indent=2,ensure_ascii=False,sort_keys=True,allow_nan=False)+"\n",encoding="utf-8")
    temp.replace(path)


def sha(path):
    h = hashlib.sha256()
    with open(path,"rb") as stream:
        for b in iter(lambda: stream.read(1024**2),b""):
            h.update(b)
    return h.hexdigest()


def table(path):
    with open(path, encoding="utf-8-sig",newline="") as f:
        rows = csv.reader(f, delimiter="\t",quoting=csv.QUOTE_NONE)
        head = next(rows,[])
        if not head or head[0].strip().lower() not in {"parent id","concept id"}:
            raise ValueError("unexpected LSDB table header: "+Path(path).name)
        for row in rows:
            if row and row[0].strip():
                yield [x.strip() for x in row]


def members(z):
    entries = {}
    size = 0
    for f in z.infolist():
        path = PurePosixPath(f.filename.replace("\\","/"))
        if f.is_dir() or "__MACOSX" in path.parts or path.name.startswith("."):
            continue
        if path.suffix.lower() != ".obj":
            continue
        if f.file_size > MAX_OBJ or f.flag_bits & 1 or ".." in path.parts or path.is_absolute():
            raise ValueError("invalid OBJ entry "+path.name)
        m = re.fullmatch(r"(FJ[0-9]+M?)",path.stem)
        if not m or m[1] in entries:
            raise ValueError("unknown or duplicate mesh ID: "+path.name)
        entries[m[1]] = f.filename
        size += f.file_size
        if size > 4*1024**3 or len(entries)>10000:
            raise ValueError("unexpected expansion")
    if not entries:
        raise ValueError("no FJ meshes found")
    return entries


def verify_file(name,path):
    if name==ARCHIVE:
        with zipfile.ZipFile(path) as z:
            entries=members(z)
            if len(entries)!=EXPECTED or not set(ROI).issubset(entries):
                raise ValueError(f"IS-A package mismatch ({len(entries)} unique OBJ). Audit official version first.")
            for entry in entries.values():
                with z.open(entry) as f:
                    while f.read(1024**2):
                        pass  # read through CRC, never extract unknown paths
    else:
        if sum(1 for _ in table(path)) < 100:
            raise ValueError("incomplete LSDB table: "+name)


def acquire(raw,archive=None,offline=False):
    raw = Path(raw)
    raw.mkdir(parents=True,exist_ok=True)
    lockfile = raw/"sources.lock.json"
    lock = json.loads(lockfile.read_text(encoding="utf-8")) if lockfile.exists() else {}
    for name in FILES:
        path = raw/name
        if archive and name==ARCHIVE and path.exists() and sha(path)!=sha(archive):
            raise ValueError("existing archive differs from supplied file; choose a new --raw directory")
        if not path.exists():
            tmp=raw/(name+".part")
            if name==ARCHIVE and archive:
                shutil.copyfile(archive,tmp)
            elif offline:
                raise FileNotFoundError(name+" is not cached")
            else:
                for trial in range(3):
                    try:
                        print("Downloading",BASE+name,flush=True)
                        with urllib.request.urlopen(BASE+name,timeout=90) as r, tmp.open("wb") as out:
                            if urlsplit(r.geturl()).scheme!="https":
                                raise ValueError("insecure redirect")
                            for chunk in iter(lambda:r.read(1024**2),b""):
                                out.write(chunk)
                                if out.tell() > (256 if name==ARCHIVE else 16)*1024**2:
                                    raise ValueError("unexpected file size")
                        break
                    except OSError:
                        if trial==2: raise
                        time.sleep(2**trial)
            verify_file(name,tmp)
            if name in lock and lock[name]["sha256"]!=sha(tmp):
                raise ValueError("source has changed, use a new cache for review: "+name)
            tmp.replace(path)
        else:
            verify_file(name,path)
        digest=sha(path)
        if name in lock and lock[name]["sha256"]!=digest:
            raise ValueError("cached bytes differ from lock: "+name)
        if name not in lock:
            lock[name]={"url":BASE+name,"bytes":path.stat().st_size,"sha256":digest,
                        "first_seen_utc":datetime.now(timezone.utc).isoformat()}
            write_json(lockfile,lock)
    return lock


def index(raw, fixture=False):
    with zipfile.ZipFile(raw/ARCHIVE) as z:
        paths=members(z)
    concepts=list(table(raw/PARTS))
    names={row[0]:row[2] for row in concepts}
    if len(concepts)!=len(names):
        raise ValueError("duplicate concept")
    pairs=[]
    for parent,pname,child,cname in table(raw/RELATIONS):
        if names.get(parent)!=pname or names.get(child)!=cname:
            raise ValueError("inconsistent relation")
        pairs.append((parent,child))
    by_fj=defaultdict(set)
    by_fma=defaultdict(set)
    for fma,label,fj,*_ in table(raw/ELEMENTS):
        if not re.fullmatch(r"FJ[0-9]+M?",fj) or not re.fullmatch(r"FMA\d+",fma):
            raise ValueError("malformed mapping: "+fj)
        if names.get(fma)!=label or fma in by_fj[fj]:
            raise ValueError("inconsistent or duplicate alias "+fj)
        by_fj[fj].add(fma)
        by_fma[fma].add(fj)
        names.setdefault(fma,label)
    for key,(_,ids) in RENAL.items():
        if set(ids)!=by_fma[key] or not set(ids).issubset(paths):
            raise ValueError(f"renal mapping changed for {key}: {sorted(by_fma[key])}")
    missing=sorted(set(by_fj)-paths.keys())
    if missing or (not fixture and len(paths)!=EXPECTED):
        raise ValueError(f"coverage failed: {len(paths)} meshes; mapped missing {missing[:10]}")
    if not fixture:
        if (set(paths)!=set(by_fj) or set(names)!=set(by_fma) or len(set(pairs))!=len(pairs)
                or any(not by_fma[c]<=by_fma[p] for p,c in pairs)):
            raise ValueError("incomplete IS-A or geometry coverage")
    items=[]
    for fj,member in sorted(paths.items()):
        # All aliases retained. The smallest covering concept is an approximate UI label.
        aliases=sorted(by_fj[fj],key=lambda key:(len(by_fma[key]),key))
        focus,role=ROI.get(fj,(None,None))
        label=names[focus] if focus else names[aliases[0]] if aliases else "Unclassified"
        items.append(dict(fj=fj,member=member,name=label,fma=aliases,role=role,focus=focus))
    atlas=dict(schema="healthhub.atlas.v1",fixture=fixture,mesh_count=len(items),
                unmapped=sorted(paths.keys()-set(by_fj)),credit=CREDIT,licence=LICENCE,
                source_units="unverified_native",concepts=names,isa_edges=pairs,items=items)
    if fixture:
        return atlas
    from .systems import enrich
    return enrich(raw,atlas)


def read_obj(stream):
    """Geometry only, in native coordinates. Never execute material or path directives."""
    verts,faces=[],[]
    for raw in stream:
        parts=raw.partition(b"#")[0].split()
        if not parts: continue
        if parts[0]==b"v":
            xyz=tuple(map(float,parts[1:4]))
            if len(xyz)!=3 or any(not math.isfinite(x) or abs(x)>1e8 for x in xyz):
                raise ValueError("invalid vertex")
            verts.append(xyz)
        elif parts[0]==b"f":
            face=[]
            for ref in parts[1:]:
                n=int(ref.split(b"/")[0])
                if n==0: raise ValueError("OBJ indices start at 1")
                face.append(n-1 if n>0 else len(verts)+n)
            if len(set(face))!=len(face) or len(face)<3:
                raise ValueError("invalid polygon")
            faces.append(face)
    if not verts or not faces or any(i<0 or i>=len(verts) for f in faces for i in f):
        raise ValueError("empty OBJ or invalid vertex index")
    return verts,faces
