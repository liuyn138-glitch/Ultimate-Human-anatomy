"""Stress the separation witnesses. Test translations are numerical faults, not motion estimates."""
import argparse
from pathlib import Path
import sys
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from hh.atlas import sha
from research.renal_lumen.ports import load, record
from research.renal_lumen.cuts import read_atlas
from research.renal_lumen.surfaces import require, unit
from research.renal_lumen.intersections import relation


def inside_triangle(point,triangle):
    a,b,c=triangle
    e=np.column_stack((b-a,c-a))
    uv=np.linalg.lstsq(e,point-a,rcond=None)[0]
    require(np.min(uv)>-1e-8 and np.sum(uv)<=1+1e-8 and
            np.linalg.norm(a+e@uv-point)<1e-9,"gap witness outside triangle")


def shift_tests(first,other,info):
    a,b=first
    c,d=other
    x,y=np.asarray(info["point_mm"]),np.asarray(info["other_point_mm"])
    inside_triangle(x,a[b[info["triangle"]-1]])
    inside_triangle(y,c[d[info["other_triangle"]-1]])
    gap=info["gap_mm"]
    require(abs(np.linalg.norm(y-x)-gap)<1e-9 and gap>1e-5,"invalid gap")
    direction=unit(y-x)
    results=[]
    for delta in sorted(set([0.,.05,.10,.20,.50,.99*gap,1.01*gap])):
        r=relation((a+delta*direction,b),other)
        results.append(dict(shift_mm=delta,**r))
    require(all(r["state"]==results[0]["state"] for r in results if r["shift_mm"]<gap),
            "possible contact closer than witness")
    return dict(gap_mm=gap,other=info["other"],direction=direction.tolist(),results=results)


def run(folder,raw):
    data,meshes=load(folder)
    group=read_atlas(raw)
    tests=[]
    for s in data["segments"]:
        name=s["id"]
        proxy=meshes[name,"proxy"][:2]
        for scope in ("nearest_source","nearest_neighbor"):
            info=s[scope]
            m=group[info["other"]]
            tests.append(dict(id=name,scope=scope,**shift_tests(proxy,(m.xyz,m.faces),info)))
    for info in data["pairs"]:
        a,b=info["segment"],info["other"]
        tests.append(dict(id=a,scope="between_proxies",
                          **shift_tests(meshes[a,"proxy"][:2],meshes[b,"proxy"][:2],info)))
    return dict(ports_sha256=sha(folder/"ports.json"),tests=tests)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--input",type=Path,required=True)
    cli.add_argument("--out",type=Path,required=True)
    cli.add_argument("--raw",type=Path,default=ROOT/"data/raw")
    args=cli.parse_args()
    result=run(args.input,args.raw)
    record(args.out,result)
    for r in result["tests"]:
        print(r["id"],r["other"],r["gap_mm"],[round(x["shift_mm"],5)
              for x in r["results"] if x["state"]=="intersect"])
