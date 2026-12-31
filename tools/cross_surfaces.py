"""Exact cross-FJ surface tests on pinned BodyParts3D source decimals. No CSG or anatomical inference."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, wait, FIRST_COMPLETED
from decimal import Decimal
import argparse
import csv
import json
from pathlib import Path
import sys
from zipfile import ZipFile

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from hh.atlas import ARCHIVE, EXPECTED, ROI, members, read_obj, sha
from tools.self_overlap import intersect, separating_axis_check, normal

# One scale across meshes. Reject excess precision rather than rounding.
SCALE = 10**12
KINDS = ("crossing","coplanar","edge_contact","contact")
FIELDS = ("candidates","degenerate_pairs","tested","sat_checked",*KINDS,"identical_triangles")
BOUND = 2**61


def require(condition, message):
    if not condition:
        raise ValueError(message)


def decimal_points(lines, xyz):
    def exact(raw):
        x = Decimal(raw.decode("ascii"))
        require(x.is_finite() and len(x.as_tuple().digits)<=24 and x.as_tuple().exponent >= -12,
                "unexpected source precision")
        n = int(x*SCALE)
        require(abs(n)<BOUND and Decimal(n)/SCALE==x, "out of lattice")
        return n
    points = [tuple(exact(v) for v in line.split()[1:4])
              for line in lines if line.split(maxsplit=1)[:1]==[b"v"]]
    require(len(points)==len(xyz),"coordinate count")
    return np.asarray(points,dtype=np.int64)


def pack(raw, folder, renal):
    lock = json.loads((ROOT/"reports/codex/sources.lock.json").read_bytes())[ARCHIVE]
    path = raw/ARCHIVE
    require(path.stat().st_size==lock["bytes"] and sha(path)==lock["sha256"],"unverified source")
    with (ROOT/"reports/codex/acceptance/self-overlap.csv").open(encoding="utf-8", newline="") as inp:
        counts = {r["fj"]: int(r["faces"]) for r in csv.DictReader(inp)}
    with ZipFile(path) as z:
        entries = members(z)
        require(set(counts)==set(entries) and len(counts)==EXPECTED, "mesh inventory drift")
        ids = sorted(ROI if renal else entries)
        bounds = np.cumsum([0]+[counts[fj] for fj in ids],dtype=np.int64)
        require(bounds[-1]==(21062 if renal else 6681030), "face count drift")
        sink = np.lib.format.open_memmap(folder/"triangles.npy",mode="w+",dtype=np.int64,
                                         shape=(int(bounds[-1]),3,3))
        for i, fj in enumerate(ids):
            lines = z.read(entries[fj]).splitlines()
            xyz, f = read_obj(lines)
            p = decimal_points(lines,xyz)
            require(len(f)==counts[fj] and all(len(t)==3 for t in f), "expected triangulated OBJ")
            sink[bounds[i]:bounds[i+1]] = p[np.asarray(f)]
            if i%250==0:
                print("read",i+1,"of",len(ids),flush=True)
        sink.flush()
    return dict(ids=ids, offsets=bounds.tolist(), source_sha256=lock["sha256"], units_per_mm=SCALE)


def candidates(packed, owner, limit=16384):
    """Morton sorting affects efficiency only. Prune a pair if both subtrees belong to one FJ."""
    a = packed.min(1)
    b = packed.max(1)
    center = (a+b)/2
    q = ((center-center.min(0))/np.maximum(1,np.ptp(center,axis=0))*1048575).astype(np.uint64)
    key = np.zeros(len(owner),np.uint64)
    for bit in range(20):
        for axis in range(3):
            key |= ((q[:,axis]>>bit)&1) << (3*bit+axis)
    perm = np.argsort(key,kind="stable")
    levels = [(a[perm],b[perm],owner[perm])]
    del a,b,key,q,center
    while len(levels[-1][0])>1:
        a,b,s = levels[-1]
        i = np.arange(0,len(a),2)
        left,right = s[i],s[np.minimum(len(s)-1,i+1)]
        levels.append((np.minimum.reduceat(a,i,axis=0),np.maximum.reduceat(b,i,axis=0),
                       np.where(left==right,left,-1)))

    def visit(i,j,k):
        if not k:
            yield np.minimum(perm[i],perm[j]),np.maximum(perm[i],perm[j])
            return
        lo,hi,tag = levels[k-1]
        for start in range(0,len(i),limit):
            x,y=i[start:start+limit]*2,j[start:start+limit]*2
            u,v=np.concatenate((x,x,x+1,x+1)),np.concatenate((y,y+1,y,y+1))
            keep=(u<=v)&(v<len(tag))
            u,v=u[keep],v[keep]
            hit=((tag[u]<0)|(tag[u]!=tag[v])) & (lo[u]<=hi[v]).all(1) & (lo[v]<=hi[u]).all(1)
            if hit.any():
                yield from visit(u[hit],v[hit],k-1)
    if len(levels)>1:
        yield from visit(np.array([0]),np.array([0]),len(levels)-1)


def batches(iterator, size=17000):
    left,right,count=[],[],0
    for x,y in iterator:
        left.append(x)
        right.append(y)
        count+=len(x)
        if count>=size:
            yield np.concatenate(left),np.concatenate(right)
            left,right,count=[],[],0
    if count:
        yield np.concatenate(left),np.concatenate(right)


def evaluate(triangles, offsets, renal, pair):
    i,j=pair
    # Cache each triangle and normal once per batch. Convert all coordinates
    # to Python integers before products, determinants and rational arithmetic.
    combined, inverse = np.unique(np.r_[i,j],return_inverse=True)
    t = [tuple(tuple(p) for p in tri) for tri in triangles[combined].tolist()]
    normals = [normal(tri) for tri in t]
    a,b = inverse.reshape(2,-1).tolist()
    first,second = np.searchsorted(offsets[1:],np.stack((i,j)),side="right")
    local_i,local_j = (i-offsets[first]+1).tolist(),(j-offsets[second]+1).tolist()
    result={}
    for u,v,p,q,ii,jj in zip(first.tolist(),second.tolist(),a,b,local_i,local_j,strict=True):
        require(u<v,"same-mesh candidate")
        key=u,v
        if key not in result:
            result[key]=(Counter(),{})
        counts,examples=result[key]
        counts["candidates"]+=1
        if not any(normals[p]) or not any(normals[q]):
            counts["degenerate_pairs"]+=1
            examples["degenerate_pairs"]=min(examples.get("degenerate_pairs",(ii,jj)),(ii,jj))
            continue
        counts["tested"]+=1
        kind=intersect(t[p],t[q],normals[p],normals[q])
        if kind or (u in renal and v in renal) or (ii*31+jj)%997==0:
            counts["sat_checked"]+=1
            require(separating_axis_check(t[p],t[q])==bool(kind),"SAT disagreement")
        if kind:
            counts[kind]+=1
            examples[kind]=min(examples.get(kind,(ii,jj)),(ii,jj))
            if kind=="coplanar" and set(t[p])==set(t[q]):
                counts["identical_triangles"]+=1
    return result


def setup(path,meta):
    global SHARED
    pts=np.load(path,mmap_mode="r",allow_pickle=False)
    SHARED=pts,np.array(meta["offsets"]),{i for i,fj in enumerate(meta["ids"]) if fj in ROI}


def work(pair):
    return evaluate(*SHARED,pair)


def compute(folder, meta, workers):
    path=folder/"triangles.npy"
    points=np.load(path,mmap_mode="r",allow_pickle=False)
    owners=np.repeat(np.arange(len(meta["ids"]),dtype=np.int32),np.diff(meta["offsets"]))
    results={}
    pending=set()
    total=0
    def collect():
        completed,_=wait(pending,return_when=FIRST_COMPLETED)
        for task in completed:
            pending.remove(task)
            for key,(counts,wit) in task.result().items():
                if key not in results:
                    results[key]=Counter(),{}
                sums,examples=results[key]
                sums.update(counts)
                for name,entry in wit.items():
                    examples[name]=min(entry,examples.get(name,entry))
    with ProcessPoolExecutor(max_workers=workers,initializer=setup,initargs=(path,meta)) as pool:
        for step,job in enumerate(batches(candidates(points,owners))):
            pending.add(pool.submit(work,job))
            total+=len(job[0])
            if len(pending)>=workers*3:
                collect()
            if step%100==0:
                print("pairs queued",total,flush=True)
        while pending:
            collect()
    require(sum(c["candidates"] for c,_ in results.values())==total,"batch mismatch")
    return results

def summarize(folder,meta,results,region):
    name="renal" if region else "body"
    ids=meta["ids"]
    sub=[fj for fj in ids if not region or fj in ROI]
    path=folder/(name+"-cross.csv")
    totals=Counter()
    touched=set()
    positive=0
    rows=0
    with path.open("x",encoding="utf-8",newline="") as out:
        writer=csv.writer(out,lineterminator="\n")
        writer.writerow(["fj_a","fj_b",*FIELDS,"first_pairs"])
        for (u,v),(counts,witness) in sorted(results.items()):
            left,right=ids[u],ids[v]
            if region and (left not in ROI or right not in ROI):
                continue
            require(counts["candidates"]==counts["tested"]+counts["degenerate_pairs"],"bookkeeping")
            totals.update(counts)
            if sum(counts[k] for k in KINDS):
                positive+=1
                touched.update((left,right))
            rows+=1
            note=" ".join(f"{k}={a}/{b}" for k,(a,b) in sorted(witness.items()))
            writer.writerow([left,right,*[counts[k] for k in FIELDS],note])
    if region:
        require(totals["sat_checked"]==totals["tested"],"incomplete SAT cross-check")
    obj=dict(schema="healthhub.atlas.cross.v1",source_sha256=meta["source_sha256"],scope=name,
             units_per_mm=SCALE,fj_count=len(sub),all_fj_pairs=len(sub)*(len(sub)-1)//2,
             fj_pairs_with_box_candidates=rows,fj_pairs_with_hits=positive,fj_with_hits=len(touched),
             triangle_pairs={k:totals[k] for k in FIELDS},table_sha256=sha(path),
             excluded="Zero-area triangles. Surface tests do not rule out containment.",
             inference="No connectivity or physiologic meaning inferred.")
    with path.with_suffix(".json").open("x",encoding="utf-8",newline="\n") as out:
        json.dump(obj,out,sort_keys=True,indent=2)
        out.write("\n")
    print(obj,flush=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--raw",type=Path,default=ROOT/"data/raw")
    p.add_argument("--scope",choices=("body","renal"),default="renal")
    p.add_argument("--workers",type=int,choices=range(1,9),default=4)
    p.add_argument("--out",type=Path,required=True)
    opt=p.parse_args()
    opt.out.mkdir(exist_ok=False,parents=True)
    meta=pack(opt.raw,opt.out,opt.scope=="renal")
    with (opt.out/"offsets.json").open("x",encoding="utf-8",newline="\n") as f:
        json.dump(meta,f)
    result=compute(opt.out,meta,opt.workers)
    summarize(opt.out,meta,result,True)
    if opt.scope=="body":
        summarize(opt.out,meta,result,False)


if __name__=="__main__":
    main()
