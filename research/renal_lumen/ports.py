"""Public surface contract. Do not assign physiological boundary conditions from this file."""
import json
from pathlib import Path
import numpy as np

from hh.atlas import ARCHIVE, ROI, sha
from .exchange import load_tagged
from .surfaces import require, measure_closed, topology
from .trunks import (read_guides, cap_geometry, GUIDES, FRAME, SCALE, N, STATIONS,
                     ROLES, TARGETS)


def _unique(pairs):
    obj=dict(pairs)
    require(len(obj)==len(pairs),"duplicate JSON field")
    return obj


def read(path):
    path=Path(path)
    require(path.is_file() and not path.is_symlink() and path.stat().st_size<=16*1024**2,
            "unexpected file")
    data=json.loads(path.read_bytes(),object_pairs_hook=_unique)
    json.dumps(data,allow_nan=False)
    return data


def record(path,value):
    with Path(path).open("x",newline="\n",encoding="utf-8") as fp:
        fp.write(json.dumps(value,sort_keys=True,ensure_ascii=False,indent=2,allow_nan=False)+"\n")


def check_meta(data):
    require(data["schema"]=="healthhub.renal-ports.v1" and data["frame"]==FRAME and
            data["units"]==dict(length="mm",area="mm^2",volume="mm^3") and
            data["axis"]==["left","posterior","superior"] and data["scale"]==SCALE and
            data["status"]=="unreviewed_local_hypotheses" and data["ring_samples"]==N and
            data["stations"]==STATIONS and data["zones"]=={"0":"wall","1":"IN","2":"OUT"},
            "wrong schema, units, axes or sampling")
    lock=read(GUIDES.parents[2]/"reports/codex/sources.lock.json")
    source=data["source"]
    require(source["guides_sha256"]==sha(GUIDES) and source["archive"]==ARCHIVE and
            source["sha256"]==lock[ARCHIVE]["sha256"] and
            source["roles"]=={k:list(v) for k,v in ROI.items()},"wrong reference")
    guides=read_guides()
    require([s["id"] for s in data["segments"]]==list(TARGETS),"unexpected, missing or duplicate segment")
    require([tuple([p["segment"],p["other"]]) for p in data["pairs"]]==
            [(a,b) for i,a in enumerate(guides) for b in list(guides)[i+1:]] and
            all(p["state"]=="separate" and not p["hits"] and p["gap_mm"]>0 for p in data["pairs"]),
            "inconsistent separation")
    for s in data["segments"]:
        name=s["id"]
        g=guides[name]
        require(s["fj"]==g.fj and len(s["ports"])==2 and np.array_equal(s["trim_mm"],g.trim)
                and np.allclose(s["axis"],g.axis,atol=1e-12,rtol=0) and
                abs(s["length_mm"]-np.linalg.norm(np.diff(g.endpoints(),axis=0)))<1e-10,
                "unexpected vessel geometry")
        check=s["proxy"]["screen"]
        require(check["eligible"] is True and check["self_hits"]=={} and
                set(check["relations"])==set(ROI) and
                all(q["state"]==("first_inside_second" if k==g.fj else "separate") and not q["hits"]
                    for k,q in check["relations"].items()),"failed collision record")
        fma,structure=ROI[g.fj]
        for i,port in enumerate(s["ports"]):
            r=ROLES[i]
            sign=2*i-1
            normal=np.array(port["outward_normal"])
            c=np.array(port["centroid_mm"])
            source=port["source"]
            require(port["port_id"]==name+"_"+r and port["side"]==name[0] and
                    port["structure"]==structure and port["fma"]==fma and port["fj"]==g.fj and
                    port["role"]==r and type(port["zone"]) is int and port["zone"]==i+1 and
                    type(port["nominal_flux_sign"]) is int and port["nominal_flux_sign"]==sign,
                    "port label, side, FJ, FMA, zone or sign")
            require(normal.shape==c.shape==(3,) and
                    np.linalg.norm(normal-sign*g.axis)<1e-10 and
                    np.linalg.norm(np.asarray(source["plane_origin_mm"])-g.endpoints()[i])<1e-9 and
                    abs((c-g.endpoints()[i])@normal)<1e-9 and c[0]*(1 if name[0]=="L" else -1)>0 and
                    0<port["area_mm2"]<source["area_mm2"] and
                    abs(port["area_mm2"]/source["area_mm2"]-port["area_ratio"])<1e-10,
                    "port geometry or outward normal")


def verify_zone(x,f,z,source,segment,is_proxy):
    label="proxy" if is_proxy else "reference"
    metrics=measure_closed(x,f)
    for key,got in metrics.items():
        require(abs(got-segment[label][key])<=1e-9*max(1,abs(got)),"surface metric "+key)
    unique,inv=np.unique(f[z==0],return_inverse=True)
    wall=topology(inv.reshape(-1,3),len(unique))
    require(wall.euler==0 and len(wall.boundary)==2,"expected connected wall with two holes")
    require((source==0).all() if is_proxy else (source[z==0]>0).all(),"wrong face provenance")
    wall_rings=[set(unique[a].tolist()) for a in wall.boundary]
    for j,port in enumerate(segment["ports"]):
        info=port if is_proxy else port["source"]
        ring,n,c,a=cap_geometry(x,f[z==j+1])
        require(set(ring.tolist()) in wall_rings and
                np.linalg.norm(n-port["outward_normal"])<1e-9 and
                np.linalg.norm(c-info["centroid_mm"])<1e-9 and abs(a-info["area_mm2"])<1e-9,
                "port and end face disagree")
        if is_proxy:
            require(np.array_equal(ring,port["ring_indices"]),"changed cap winding or ring IDs")
        else:
            require(np.array_equal(x[np.sort(ring)],info["coordinates_mm"]),"reference trace mismatch")


def load(folder):
    folder=Path(folder)
    data=read(folder/"ports.json")
    check_meta(data)
    require(set(data["experiments_sha256"])=={"traces.json","plane-tests.json","trim-tests.json"},
            "experimental files")
    for name,digest in data["experiments_sha256"].items():
        require(sha(folder/name)==digest,"changed file "+name)
    meshes={}
    for s in data["segments"]:
        for label in ("reference","proxy"):
            path=folder/(s["id"]+"-"+label+".vtp")
            require(sha(path)==s[label+"_sha256"],"changed surface "+path.name)
            mesh=load_tagged(path)
            verify_zone(*mesh,s,label=="proxy")
            meshes[s["id"],label]=mesh
    return data,meshes
