"""Assemble only public reference geometry, calculated fields and PNG views for the offline app."""
import argparse
import base64
import csv
import json
from pathlib import Path
import sys

import numpy as np
from vtkmodules.vtkIOXML import vtkXMLPolyDataReader
from vtkmodules.util.numpy_support import vtk_to_numpy

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.port_views import public_png
from hh.atlas import sha, ARCHIVE, ROI, CREDIT
from research.renal_lumen.cuts import read_atlas
from research.renal_lumen.ports import load, read
from research.renal_lumen.profiles import Patch, read_cycle, CASES, FLOW_SHA, signed_integral
from research.renal_lumen.rings import transport
from research.renal_lumen.surfaces import require


def geometry(points,faces):
    ids,inv=np.unique(faces,return_inverse=True)
    return dict(x=np.round(points[ids].ravel(),6).tolist(),f=inv.ravel().tolist())


def display_profile(path,port,profile,nodes):
    """Sample the finest P1 field at a nested level-3 grid for display only."""
    require(sha(path)==profile["sha256"],"changed profile")
    reader=vtkXMLPolyDataReader()
    reader.SetFileName(str(path))
    reader.Update()
    mesh=reader.GetOutput()
    x=vtk_to_numpy(mesh.GetPoints().GetData())
    f=vtk_to_numpy(mesh.GetPolys().GetConnectivityArray()).reshape(-1,3)
    v=vtk_to_numpy(mesh.GetPointData().GetVectors())
    require(abs(signed_integral(x,f,v)-port["nominal_flux_sign"])<1e-9,"wrong field orientation")
    center=np.array(port["centroid_mm"])
    n=np.array(port["outward_normal"])
    frame=transport(n[None])[0]
    p=Patch.fan((nodes[port["ring_indices"]]-center)@frame.T)
    for _ in range(3):
        p=p.refine()
    count=len(p.xy)
    require(np.max(abs(x[:count]-(center+p.xy@frame)))<1e-8,"not a nested field")
    speed=np.linalg.norm(v,axis=1)
    return dict(**geometry(x[:count],p.f),speed=speed[:count].round(7).tolist(),peak=float(max(speed)))


def plain(v):
    return np.array(v).round(7).tolist()


def assemble(folder,fields,views,raw):
    data,meshes=load(folder)
    ref=read_atlas(raw)
    metadata=read(fields/"profiles.json")
    trace=read(folder/"plane-tests.json")
    checks=read(views/"views.json")
    digest=sha(folder/"ports.json")
    require(sha(raw/ARCHIVE)==data["source"]["sha256"] and digest==metadata["ports_sha256"] and
            metadata["waveform_sha256"]==FLOW_SHA and
            sha(fields/"fluxes.csv")==metadata["table_sha256"],"source drift")
    native={k:dict(**geometry(m.xyz,m.faces),role=ROI[k][1]) for k,m in ref.items()}
    fallback={}
    for row in checks["views"]:
        filename=row["image"]
        require(Path(filename).name==filename and filename.endswith(".png"),"render name")
        if filename=="overview.png":
            continue
        path=views/filename
        require(sha(path)==row["sha256"],"changed image")
        fallback[path.stem]="data:image/png;base64,"+base64.b64encode(public_png(path)).decode("ascii")
    ports={}
    segments={}
    signals=read_cycle(ROOT/"examples/renal.csv")
    with (fields/"fluxes.csv").open(encoding="utf-8",newline="") as inp:
        rows=list(csv.DictReader(inp))
    require(len(rows)==960,"table length")
    for s in data["segments"]:
        name=s["id"]
        x,f,z,_=meshes[name,"proxy"]
        y,h,t,_=meshes[name,"reference"]
        basis=transport(np.array([s["axis"]]))[0]
        segments[name]=dict(wall=geometry(x,f[z==0]),original=geometry(y,h[t==0]),
                            axis=s["axis"],length=s["length_mm"],fj=s["fj"],
                            gap=s["nearest_neighbor"]["gap_mm"],near=s["nearest_neighbor"]["other"])
        for p in s["ports"]:
            src=p["source"]
            key=p["port_id"]
            variants=[dict(mode="base",value=0,origin=src["centroid_mm"],axis=s["axis"],
                           area=src["area_mm2"],ring=plain(src["coordinates_mm"]))]
            for r in trace:
                if r["port_id"]!=key:
                    continue
                require(r["valid"],"review invalid plane separately")
                variants.append(dict(mode=r["mode"],value=r["value"],origin=r["origin_mm"],
                                     axis=r["axis"],area=r["area_mm2"],ring=plain(r["coordinates_mm"])))
            wave={}
            for case in CASES:
                selected=[r for r in rows if r["case"]==case and r["side"]==p["side"]]
                column=name[-1].lower()+"_"+p["role"].lower()+"_ml_s"
                arr=np.array([float(r[column]) for r in selected])
                require([int(r["step"]) for r in selected]==list(range(1,241)) and
                        np.max(abs(arr-p["nominal_flux_sign"]*
                                   signals[case,p["side"]][:,int(name[-1]=="V")]))<1e-9,"gain or step mismatch")
                wave[case]=arr.round(10).tolist()
            field=display_profile(fields/(key+".vtp"),p,metadata["ports"][key],x)
            ports[key]=dict(id=key,sid=name,fj=p["fj"],fma=p["fma"],role=p["role"],area=p["area_mm2"],
                    center=p["centroid_mm"],normal=p["outward_normal"],basis=plain(basis),trials=variants,
                    ring=plain(x[p["ring_indices"]]),cap=geometry(x,f[z==p["zone"]]),wave=wave,field=field)
    require(set(fallback)=={"atlas",*ports} and len(segments)==4 and len(ports)==8,"incomplete interface")
    return dict(credit=CREDIT,atlas=native,ports=ports,segments=segments,fallback=fallback,digest=digest,
                traceDigest=sha(folder/"plane-tests.json"),profileDigest=sha(fields/"profiles.json"))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--raw",type=Path,default=ROOT/"data/raw")
    for key in ("input","fields","views","out"):
        p.add_argument("--"+key,type=Path,required=True)
    a=p.parse_args()
    result=assemble(a.input,a.fields,a.views,a.raw)
    with a.out.open("x",encoding="utf8",newline="\n") as f:
        json.dump(result,f,ensure_ascii=False,allow_nan=False,separators=(",",":"))
    print("App data",a.out.stat().st_size,"bytes",sha(a.out))
