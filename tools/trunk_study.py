"""Build and test four disjoint local surface hypotheses in common coordinates."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from itertools import combinations
from pathlib import Path
import sys

import numpy as np

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from hh.atlas import ARCHIVE, CREDIT, LICENCE, ROI, sha
from research.renal_lumen.surfaces import require
from research.renal_lumen.ports import load, record
from research.renal_lumen.cuts import read_atlas
from research.renal_lumen.clearance import nearest
from research.renal_lumen.exchange import tagged, load_tagged
from research.renal_lumen.intersections import relation
from research.renal_lumen.trunks import (GUIDES, FRAME, read_guides, trim_trials, run_segment,
                                        SCALE, N, STATIONS)


def one(args):
    name,folder,raw=args
    g=read_guides()[name]
    roi=read_atlas(raw)
    report,traces,perturb,reference,proxy=run_segment(g,roi)
    for label,asset in (("reference",reference),("proxy",proxy)):
        path=folder/f"{name}-{label}.vtp"
        tagged(path,*asset)
        report[label+"_sha256"]=sha(path)
    a=proxy[0],np.vstack(proxy[1])
    surfaces={k:(v.xyz,v.faces) for k,v in roi.items()}
    report["nearest_source"]=nearest(a,{g.fj:surfaces.pop(g.fj)})
    report["nearest_neighbor"]=nearest(a,surfaces)
    print(name,"accepted for technical review",flush=True)
    return report,traces,perturb,trim_trials(g,roi)


def assemble(raw,folder,workers):
    require(1<=workers<=4,"workers must be 1 to 4")
    folder.mkdir(parents=True,exist_ok=False)
    guides=read_guides()
    with ProcessPoolExecutor(max_workers=workers) as pool:
        rows=list(pool.map(one,[(k,folder,raw) for k in guides]))
    surfaces={}
    for k in guides:
        x,f,_,_=load_tagged(folder/f"{k}-proxy.vtp")
        surfaces[k]=x,f
    pairs=[]
    for a,b in combinations(surfaces,2):
        test=relation(surfaces[a],surfaces[b])
        require(test["state"]=="separate","proxy conflicts")
        pairs.append(dict(segment=a,**test,**nearest(surfaces[a],{b:surfaces[b]})))
    source=dict(credit=CREDIT,licence=LICENCE,archive=ARCHIVE,sha256=sha(raw/ARCHIVE),
                roles=ROI,guides_sha256=sha(GUIDES))
    data=dict(schema="healthhub.renal-ports.v1",frame=FRAME,source=source,units=dict(length="mm",
              area="mm^2",volume="mm^3"),axis=["left","posterior","superior"],scale=SCALE,
              ring_samples=N,stations=STATIONS,zones={"0":"wall","1":"IN","2":"OUT"},
              status="unreviewed_local_hypotheses",
              limitations=["not a measured lumen","no inferred connectivity or patient input",
                           "no physiological boundary data","no 3D flow solution"],
              segments=[r[0] for r in rows],pairs=pairs)
    perturb=[q for r in rows for q in r[2]]
    record(folder/"traces.json",{r[0]["id"]:r[1] for r in rows})
    record(folder/"plane-tests.json",perturb)
    record(folder/"trim-tests.json",[q for r in rows for q in r[3]])
    data["experiments_sha256"]={s:sha(folder/s) for s in ["traces.json","plane-tests.json","trim-tests.json"]}
    record(folder/"ports.json",data)
    reduced=dict(ports_sha256=sha(folder/"ports.json"),segments=[],pairs=pairs,source=source)
    for s in data["segments"]:
        def simplify(r):
            out=dict(r)
            if "screen" in out:
                check=out.pop("screen")
                out.update(eligible=check["eligible"],self_hits=check["self_hits"],
                           nonseparate={k:v for k,v in check["relations"].items() if v["state"]!="separate"})
            return out
        row={k:v for k,v in s.items() if k not in ("ports","experiments","proxy")}
        row["experiments"]=[simplify(z) for z in s["experiments"]]
        row["ports"]=[]
        for port in s["ports"]:
            rr=[q for q in perturb if q["port_id"]==port["port_id"]]
            deltas=[q["relative_change"] for q in rr if q["valid"]]
            row["ports"].append(dict(**{k:v for k,v in port.items() if k not in ("source","ring_indices")},
               source_area_mm2=port["source"]["area_mm2"],perturbations=len(rr),valid=len(deltas),
               min_relative_change=min(deltas),max_relative_change=max(deltas)))
        reduced["segments"].append(row)
    record(folder/"study.json",reduced)
    load(folder)
    print("independent domains",len(rows),"pair tests",len(pairs),"plane trials",len(perturb))


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--raw",type=Path,default=ROOT/"data/raw")
    cli.add_argument("--workers",type=int,default=2)
    cli.add_argument("--out",type=Path,required=True)
    args=cli.parse_args()
    assemble(args.raw,args.out,args.workers)


if __name__=="__main__":
    main()
