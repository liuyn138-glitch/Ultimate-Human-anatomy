"""Sensitivity to missing stations. No clinical or spatial parameters leave the local study."""
import argparse
import json
from pathlib import Path
import sys
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.contour_study import load, summarize
from tools.vmr_geometry import verify, MODELS
from research.renal_lumen.rings import interpolate, error, polygon, resample, simple
from research.renal_lumen.surfaces import require


def log_shape(track, left, right, station, n):
    """Recenter and rescale a transported interpolant to an interpolated log area."""
    shape=interpolate(track,left,right,station,n,"transport")
    area,center=polygon(shape)
    l,r=left.station,right.station
    s=track.arclength
    f=(s[station]-s[l])/(s[r]-s[l])
    target=np.exp((1-f)*np.log(polygon(left.xy)[0])+f*np.log(polygon(right.xy)[0]))
    return center+np.sqrt(target/area)*(shape-center)


def sample(track, seq, i, half_gap, method):
    left,truth,right=seq[i-half_gap],seq[i],seq[i+half_gap]
    radii=[np.sqrt(polygon(c.xy)[0]/np.pi) for c in (left,right)]
    distance=track.arclength[right.station]-track.arclength[left.station]
    metrics=dict(gap_over_reference_radius=distance/np.mean(radii))
    try:
        if method=="log_area":
            guess=log_shape(track,left,right,truth.station,96)
        else:
            guess=interpolate(track,left,right,truth.station,96,method)
    except ValueError:
        return dict(metrics,invalid=True)
    simple(guess)
    return dict(metrics,invalid=False,**error(truth.xy,guess))


def distribution(rows):
    valid=[v for v in rows if not v["invalid"]]
    result=dict(targets=len(rows),failed=len(rows)-len(valid))
    if not valid:
        return result
    rel=[row["relative_area_error"] for row in valid]
    result.update(relative_area=summarize(rel),over_25_percent=sum(float(v)>.25 for v in rel),
                  over_50_percent=sum(float(v)>.50 for v in rel),
                  normalized_gap=summarize([r["gap_over_reference_radius"] for r in valid]),
                  symmetric_p95_distance=summarize([r["symmetric_p95_distance"] for r in valid]))
    return result


def run(base):
    paths=[]
    for project in MODELS:
        verify(project,base)
        for name in MODELS[project][4]:
            track,seq,_,_=load(base/project,name)
            paths.append((track,seq))
    report=dict(schema="healthhub.gap-study.v1", exploratory=True, clinical_use=False,
                all_targets={}, common_targets=[], resampling_only={})
    for n in (24,48,96):
        loss=[abs(polygon(resample(s.xy,n))[0]/polygon(s.xy)[0]-1) for _,seq in paths for s in seq]
        report["resampling_only"][str(n)]=summarize(loss)
    for method in ("chord","transport","log_area"):
        rows=[sample(t,seq,i,1,method) for t,seq in paths for i in range(1,len(seq)-1)]
        report["all_targets"][method]=distribution(rows)
        if method=="transport":
            report["conditional_on_gap"]={}
            for lo,hi in [(0,2),(2,4),(4,np.inf)]:
                selected=[r for r in rows if lo<=r["gap_over_reference_radius"]<hi]
                report["conditional_on_gap"][f"[{lo},{hi})"]=distribution(selected)
            counts=[sum(sample(t,seq,i,1,method).get("relative_area_error",0)>.25 for i in range(1,len(seq)-1))
                    for t,seq in paths]
            report["most_large_errors_in_one_track"]=int(max(counts))
    # Re-use the same interior targets across all three distances. When half_gap
    # is 3, the predictor never sees the five intervening contours.
    paired=[]
    for half in (1,2,3):
        data=[sample(t,seq,i,half,"transport") for t,seq in paths for i in range(3,len(seq)-3)]
        require(len(data)==70, "changed paired targets")
        report["common_targets"].append(dict(half_gap=half,**distribution(data)))
        paired.append(data)
    report["larger_error_at_widest_gap"]=sum(
        int(a["relative_area_error"]<b["relative_area_error"]) for a,b in zip(paired[0],paired[-1],strict=True)
        if not a["invalid"] and not b["invalid"])
    return report


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    args=p.parse_args()
    result=run(args.input)
    with args.out.open("x",encoding="utf-8",newline="\n") as f:
        json.dump(result,f,sort_keys=True,indent=2,allow_nan=False)
        f.write("\n")
    for r in result["common_targets"]:
        print(r["half_gap"],r["targets"],r["failed"],r.get("relative_area"))
