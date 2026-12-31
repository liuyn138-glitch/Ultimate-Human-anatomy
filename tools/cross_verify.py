"""Independently check the cross-FJ counts using an interval sweep and the reviewed segment tests.

The newer cloud predicate is used locally with no changes to validation/. The
candidate generator, pack verification and orchestration are local Codex work.
"""
import argparse
import csv
from concurrent.futures import ProcessPoolExecutor, as_completed
from fractions import Fraction
import json
from pathlib import Path, PurePosixPath
import sys
from zipfile import ZipFile
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
sys.path.insert(0,str(ROOT/"validation"))
from hh.atlas import ARCHIVE, ROI, sha
from self_intersection import triangles_meet, normal


def require(value,message):
    if not value:
        raise ValueError(message)


def verify_chunk(args):
    archive,packed,meta,group=args
    t=np.load(packed,mmap_mode="r",allow_pickle=False)
    checked=0
    with ZipFile(archive) as z:
        entries={PurePosixPath(name).stem:name for name in z.namelist() if name.endswith(".obj")}
        for i in group:
            verts,faces=[],[]
            for line in z.read(entries[meta["ids"][i]]).decode("utf-8-sig").splitlines():
                parts=line.split()
                if not parts:
                    continue
                if parts[0]=="v":
                    vals=[Fraction(s)*meta["units_per_mm"] for s in parts[1:4]]
                    require(all(v.denominator==1 for v in vals),"inexact lattice")
                    verts.append([v.numerator for v in vals])
                elif parts[0]=="f":
                    faces.append([int(item.split("/")[0])-1 for item in parts[1:]])
            p,f=np.asarray(verts,dtype=np.int64),np.asarray(faces,dtype=np.int64)
            require(f.min()>=0 and f.max()<len(p) and f.ndim==2 and f.shape[1]==3,
                    "unexpected face indexing")
            a,b=meta["offsets"][i:i+2]
            require(np.array_equal(t[a:b],p[f]),"original decimal replay failed")
            checked+=len(f)
    return checked


def sweep(a,b,limit=262144):
    """Boxes (3,N), no Morton hierarchy. Select all pairs whose three intervals meet.

    For [a0,a1] to meet [b0,b1], b0 is in [a0-B,a1] if all widths
    of b are at most B. An inclusive second pass removes false positives.
    """
    al,ah=a
    bl,bh=b
    if not len(al[0]) or not len(bl[0]):
        return
    require(len(bl[0])<=limit,"batch bound")
    # Axis choice changes work only. No geometry decisions on rounded values.
    spans=np.maximum(1.,np.maximum(ah.max(1),bh.max(1))-np.minimum(al.min(1),bl.min(1)))
    width=(bh-bl).max(1)
    k=int(np.argmin((width+(ah-al).mean(1))/spans))
    order=np.argsort(bl[k],kind="stable")
    sorted_low=bl[k,order]
    begin=np.searchsorted(sorted_low,al[k]-width[k],side="left")
    end=np.searchsorted(sorted_low,ah[k],side="right")
    size=end-begin
    prefix=np.r_[0,np.cumsum(size)]
    i=0
    while i<len(begin):
        j=int(np.searchsorted(prefix,prefix[i]+limit,side="right"))-1
        require(j>i,"stalled sweep")
        count=int(prefix[j]-prefix[i])
        if count:
            ai=np.repeat(np.arange(i,j),size[i:j])
            bi=order[np.arange(count)+(begin[ai]-prefix[ai]+prefix[i])]
            selected=np.ones(len(ai),bool)
            for axis in range(3):
                selected&=(al[axis,ai]<=bh[axis,bi]) & (bl[axis,bi]<=ah[axis,ai])
            if selected.any():
                yield ai[selected],bi[selected]
        i=j


def init_worker(packed,path,meta):
    global T,BOXES,START
    T=np.load(packed,mmap_mode="r",allow_pickle=False)
    BOXES=np.load(path,mmap_mode="r",allow_pickle=False)
    START=meta["offsets"]


def inside(mesh,lo,hi):
    i,j=START[mesh:mesh+2]
    valid=np.ones(j-i,bool)
    for axis in range(3):
        valid&=(BOXES[0,axis,i:j]<=hi[axis]) & (BOXES[1,axis,i:j]>=lo[axis])
    return np.flatnonzero(valid)+i


def classify(a,b):
    if len(a)>len(b):
        a,b=b,a
    counts=np.zeros(3,np.int64)
    if not len(a):
        return (0,0,0)
    for left,right in sweep(BOXES[:,:,a],BOXES[:,:,b]):
        for start in range(0,len(left),25000):
            x=a[left[start:start+25000]]
            y=b[right[start:start+25000]]
            unique,rev=np.unique(np.r_[x,y],return_inverse=True)
            triangles=T[unique].tolist()
            normals=[normal(t) for t in triangles]
            ia,ib=rev.reshape(2,-1).tolist()
            hits,excluded=0,0
            for u,v in zip(ia,ib,strict=True):
                if any(normals[u]) and any(normals[v]):
                    hits+=triangles_meet(triangles[u],triangles[v],normals[u],normals[v])
                else:
                    excluded+=1
            counts+=[len(x),excluded,hits]
    return tuple(counts.tolist())


def check_pairs(group):
    res={}
    for u,v,lo,hi in group:
        a=inside(u,lo,hi)
        if not len(a):
            continue
        b=inside(v,lo,hi)
        stats=classify(a,b)
        if stats[0]:
            res[u,v]=stats
    return res


def verify(raw,folder,out,workers,scope):
    path=raw/ARCHIVE
    pin=json.loads((ROOT/"reports/codex/sources.lock.json").read_bytes())[ARCHIVE]["sha256"]
    meta=json.loads((folder/"offsets.json").read_bytes())
    require(sha(path)==pin==meta["source_sha256"] and meta["units_per_mm"]==10**12,"source hash")
    packed=folder/"triangles.npy"
    ids=meta["ids"]
    require(len(set(ids))==(2234 if scope=="body" else len(ROI))==len(ids)
            and ids==sorted(ids) and ROI.keys()<=set(ids), "identity mismatch")
    t=np.load(packed,mmap_mode="r",allow_pickle=False)
    n=6681030 if scope=="body" else 21062
    require(t.shape==(n,3,3) and t.dtype==np.int64 and meta["offsets"][0]==0
            and meta["offsets"][-1]==n and np.all(np.diff(meta["offsets"])>0)
            and len(meta["offsets"])==len(ids)+1, "pack dimensions")
    out.mkdir(parents=True,exist_ok=False)
    with ProcessPoolExecutor(max_workers=workers) as pool:
        args=[(path,packed,meta,list(range(i,len(ids),workers))) for i in range(workers)]
        checked=sum(pool.map(verify_chunk,args))
    require(checked==len(t),"incomplete verification")
    print("independent Fraction parser matched",checked,"triangles",flush=True)
    where=out/"boxes.npy"
    boxes=np.lib.format.open_memmap(where,mode="w+",dtype=np.int64,shape=(2,3,n))
    boxes[0]=t.min(1).T
    boxes[1]=t.max(1).T
    boxes.flush()
    low=np.minimum.reduceat(boxes[0],meta["offsets"][:-1],axis=1)
    high=np.maximum.reduceat(boxes[1],meta["offsets"][:-1],axis=1)
    todo=[(int(u),int(v),np.maximum(low[:,u],low[:,v]),np.minimum(high[:,u],high[:,v]))
          for u in range(len(ids)) for v in np.flatnonzero(
              np.all((low[:,u,None]<=high)&(high[:,u,None]>=low),axis=0)) if u<v]
    print("overlapping mesh boxes",len(todo),flush=True)
    results={}
    with ProcessPoolExecutor(max_workers=workers,initializer=init_worker,initargs=(packed,where,meta)) as pool:
        jobs=[pool.submit(check_pairs,todo[i:i+32]) for i in range(0,len(todo),32)]
        for i,future in enumerate(as_completed(jobs)):
            results.update(future.result())
            if (i+1)%200==0:
                print("finished",i+1,"of",len(jobs),flush=True)
    # Read the result under test only after the independent pass.
    table=folder/(scope+"-cross.csv")
    expected={}
    idx={name:k for k,name in enumerate(ids)}
    with table.open(encoding="utf-8",newline="") as f:
        for row in csv.DictReader(f):
            key=idx[row["fj_a"]],idx[row["fj_b"]]
            require(key not in expected,"duplicate row")
            expected[key]=int(row["candidates"]),int(row["degenerate_pairs"]),sum(
                int(row[k]) for k in ("crossing","contact","coplanar","edge_contact"))
    require(results==expected, "cross-FJ candidate, degeneracy or intersection count mismatch")
    candidates,degenerate,hits=np.sum(list(results.values()),axis=0).tolist()
    report=dict(schema="healthhub.cross.replay.v1",scope=scope,triangles=n,archive_sha256=pin,
                method="independent Fraction parsing, per-FJ interval sweep, determinant edge test",
                mesh_boxes_overlap=len(todo),rows=len(results),different_rows=0,table_sha256=sha(table),
                candidates=candidates,excluded_zero_area=degenerate,hits=hits,
                classification_checked=False,clinical_use=False)
    with (out/(scope+"-recheck.json")).open("x",encoding="utf-8",newline="\n") as f:
        json.dump(report,f,sort_keys=True,indent=2)
        f.write("\n")
    print(report,flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--scope",choices=("body","renal"),default="renal")
    p.add_argument("--raw",type=Path,default=ROOT/"data/raw")
    p.add_argument("--audit",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--workers",type=int,choices=range(1,9),default=4)
    opt=p.parse_args()
    verify(opt.raw,opt.audit,opt.out,opt.workers,opt.scope)
