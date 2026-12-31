"""Rerun the pinned contour reconstruction and leave-one-section-out study. Aggregate outputs only."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from research.renal_lumen.vtp import xml
from research.renal_lumen.surfaces import require
from research.renal_lumen.intersections import screen
from research.renal_lumen.rings import Track, Section, polygon, simple, error, interpolate, loft
from tools.vmr_geometry import MODELS, verify


def xyz(node):
    return np.array([float(node.attrib[k]) for k in "xyz"])


def load(folder, name):
    group = xml(folder/(name+".ctgr"),group=True).find("contourgroup")
    path = xml(folder/(name+".pth"),group=True).find("path")
    require(group.attrib["path_name"]==name and group.attrib["path_id"]==path.attrib["id"],
            "path mismatch")
    pts = path.findall(".//path_point")
    require([int(p.attrib["id"]) for p in pts]==list(range(len(pts))), "path index")
    q = np.array([xyz(p.find("pos")) for p in pts])
    t = np.array([xyz(p.find("tangent")) for p in pts])
    tr = Track.create(q,t)
    seq, flips, plane_errors = [], 0, []
    for k,c in enumerate(group.findall("./timestep/contour")):
        require(c.attrib["closed"]=="true" and int(c.attrib["id"])==k, "ambiguous contour order")
        ref = c.find("path_point")
        i = int(ref.attrib["id"])
        require(0<=i<len(pts) and (not seq or i>seq[-1].station), "wrong station")
        require(np.array_equal(xyz(ref.find("pos")),q[i]) and np.array_equal(xyz(ref.find("tangent")),t[i]),
                "contour and path frames differ")
        x = np.array([xyz(p) for p in c.findall("contour_points/point")])
        xy = (x-q[i])@tr.basis[i].T
        simple(xy)
        signed,_ = polygon(xy)
        if signed<0:
            xy=xy[::-1].copy()
            flips+=1
        plane_errors.append(float(abs((x-q[i])@tr.tangents[i]).max()/np.sqrt(abs(signed)/np.pi)))
        seq.append(Section(i,xy))
    require(len(seq)>=3 and max(plane_errors)<.001, "unreviewed section coverage or nonplanarity")
    return tr,seq,flips,max(plane_errors)


def summarize(x):
    x = np.asarray(x, float)
    require(np.isfinite(x).all() and x.size>0, "missing results")
    return dict(median=float(np.median(x)), p95=float(np.quantile(x,.95)), maximum=float(x.max()))


def reconstruct(cases, n):
    results = []
    for tr,seq in cases:
        x, parts, m = loft(tr, seq, n)
        intersections = screen(x,np.vstack(parts))
        results.append((m,intersections))
    return results


def holdout(cases, method, n):
    out = []
    for tr,seq in cases:
        for left,actual,right in zip(seq,seq[1:],seq[2:]):
            # Only the path index, never the interior shape, enters the predictor.
            predicted = interpolate(tr,left,right,actual.station,n,method)
            out.append(error(actual.xy,predicted))
    return out


def run(base):
    cases=[]
    flips=0
    maximum=0.
    for project in MODELS:
        verify(project,base)
        for name in MODELS[project][4]:
            tr,seq,k,m=load(base/project,name)
            cases.append((tr,seq))
            flips+=k
            maximum=max(maximum,m)
    length=sum(len(seq) for _,seq in cases)
    require(len(cases)==8 and length==118,"changed selection")
    res=dict(schema="healthhub.contour-study.v1", clinical_use=False, paths=len(cases), sections=length,
             reversed_to_match_tangent=flips, maximum_projection_distance_over_equivalent_radius=maximum,
             interior_sections=length-2*len(cases), results=[],
             scope="Published renal artery contours. Path known. Unbranched, no transfer of BC or diameter.")
    previous=None
    for n in (24,48,96):
        values=reconstruct(cases,n)
        totals=Counter()
        for m,bad in values:
            totals.update(bad)
        row=dict(samples=n,
                 closed_positive_volume=sum(m["signed_volume"]>0 for m,_ in values),
                 no_detected_overlap=sum(not bad for _,bad in values),
                 worst_area_closure=max(m["area_closure"] for m,_ in values),
                 bad_triangle_pairs=dict(sorted(totals.items())), holdout={})
        if previous:
            row["relative_volume_change_from_previous"]=summarize([
                abs(m["signed_volume"]/a["signed_volume"]-1)
                for (m,_),(a,_) in zip(values,previous,strict=True)])
        previous=values
        scores={}
        for method in ("chord","transport"):
            data=holdout(cases,method,n)
            require(len(data)==res["interior_sections"],"lost a holdout")
            scores[method]=data
            row["holdout"][method]={k:summarize([r[k] for r in data]) for k in data[0]}
        row["transport_strictly_lower"]={
            k:sum(b[k]<a[k] for a,b in zip(scores["chord"],scores["transport"],strict=True))
            for k in scores["chord"][0]}
        res["results"].append(row)
        print(n, row["no_detected_overlap"], row["bad_triangle_pairs"], row["transport_strictly_lower"],flush=True)
    return res


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    opt=p.parse_args()
    result=run(opt.input)
    with opt.out.open("x",encoding="utf-8",newline="\n") as f:
        json.dump(result,f,indent=2,allow_nan=False,sort_keys=True)
        f.write("\n")
