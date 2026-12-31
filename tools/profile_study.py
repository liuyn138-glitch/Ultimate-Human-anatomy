"""Solve 2D Dirichlet test problems and replay fixed 0D waveforms across eight trial ports."""
import argparse
import csv
from pathlib import Path
import sys

import numpy as np
import scipy
from vtkmodules.vtkCommonCore import vtkPoints, vtkVersion
from vtkmodules.vtkCommonDataModel import vtkCellArray, vtkPolyData
from vtkmodules.vtkFiltersParallel import vtkIntegrateAttributes
from vtkmodules.vtkIOXML import vtkXMLPolyDataReader, vtkXMLPolyDataWriter
from vtkmodules.util.numpy_support import vtk_to_numpy, numpy_to_vtk, numpy_to_vtkIdTypeArray

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from hh.atlas import sha
from research.renal_lumen.ports import load, record
from research.renal_lumen.profiles import (read_cycle, disk_flux, solve, manufactured_error, Patch,
                                           exact_value, templates, replay, FLOW_SHA)
from research.renal_lumen.surfaces import require

VECTOR="TemplateVelocity_mm_s_at_1mL_s"


def vtp(path,mesh,port):
    x,f,phi,vel=mesh
    p=vtkPoints()
    p.SetData(numpy_to_vtk(x,deep=True))
    c=vtkCellArray()
    c.SetData(numpy_to_vtkIdTypeArray(np.arange(len(f)+1,dtype=np.int64)*3,deep=True),
              numpy_to_vtkIdTypeArray(f.ravel().astype(np.int64),deep=True))
    poly=vtkPolyData()
    poly.SetPoints(p)
    poly.SetPolys(c)
    scalars=numpy_to_vtk(phi,deep=True)
    scalars.SetName("Poisson_mm2")
    vec=numpy_to_vtk(vel,deep=True)
    vec.SetName(VECTOR)
    poly.GetPointData().SetScalars(scalars)
    poly.GetPointData().SetVectors(vec)
    writer=vtkXMLPolyDataWriter()
    writer.SetFileName(str(path))
    writer.SetInputData(poly)
    writer.SetDataModeToAppended()
    writer.SetCompressorTypeToZLib()
    require(not path.exists() and writer.Write()==1,"VTK write")
    reader=vtkXMLPolyDataReader()
    reader.SetFileName(str(path))
    reader.Update()
    got=reader.GetOutput()
    arrays=[got.GetPoints().GetData(),got.GetPolys().GetConnectivityArray(),
            got.GetPointData().GetScalars(),got.GetPointData().GetVectors()]
    for raw,want in zip(arrays,(x,f.ravel(),phi,vel),strict=True):
        require(np.array_equal(vtk_to_numpy(raw),want),"P1 surface field changed")
    integrator=vtkIntegrateAttributes()
    integrator.SetInputData(got)
    integrator.Update()
    totals=integrator.GetOutput()
    area=totals.GetCellData().GetArray("Area").GetValue(0)
    integrated_vector=np.asarray(totals.GetPointData().GetArray(VECTOR).GetTuple(0))
    q=float(integrated_vector@port["outward_normal"]/1000)
    require(abs(area/port["area_mm2"]-1)<1e-9 and abs(q-port["nominal_flux_sign"])<1e-9,
            "VTK independent field integral")
    return q


def manufactured():
    a=np.arange(12)*np.pi/6
    p=Patch.fan(np.column_stack((np.cos(a),np.sin(a))))
    rows=[]
    for k in range(6):
        if k:
            p=p.refine()
        phi,metrics=solve(p,exact_value)
        row=dict(level=k,**metrics,**manufactured_error(p,phi))
        if k:
            for norm in ("l2","h1_seminorm"):
                row[norm+"_order"]=float(np.log2(rows[-1][norm]/row[norm]))
        rows.append(row)
    require(rows[-1]["l2_order"]>1.98 and rows[-1]["h1_seminorm_order"]>.99,"convergence")
    return rows


def run(folder,out,flow):
    data,meshes=load(folder)
    cycle=read_cycle(flow)
    out.mkdir(parents=True,exist_ok=False)
    report=dict(schema="healthhub.2d-profile.v1",ports_sha256=sha(folder/"ports.json"),
                waveform_sha256=FLOW_SHA,scipy=scipy.__version__,numpy=np.__version__,vtk=vtkVersion.GetVTKVersion(),
                disk=[disk_flux(n) for n in (8,16,32,64,128,256)],manufactured=manufactured(),
                meaning="2D scalar Poisson shape scaled to a synthetic 0D flux. No 3D velocity solution.",
                ports={})
    gains={}
    for segment in data["segments"]:
        points=meshes[segment["id"],"proxy"][0]
        for port in segment["ports"]:
            name=port["port_id"]
            seq=[]
            for mesh,m in templates(points,port):
                if seq:
                    last=seq[-1]["integral_mm4"]
                    require(m["integral_mm4"]>last,"non-nested or inconsistent P1 results")
                    m["integral_relative_change"]=1-last/m["integral_mm4"]
                seq.append(m)
            path=out/(name+".vtp")
            gains[name]=vtp(path,mesh,port)
            report["ports"][name]=dict(vtk_signed_unit_flow_ml_s=gains[name],levels=seq,sha256=sha(path))
            print(name,"vtk unit flux",gains[name],"last change",seq[-1]["integral_relative_change"],flush=True)
    report["flux_balance"],records=replay(data,cycle,gains)
    table=out/"fluxes.csv"
    with table.open("x",encoding="utf-8",newline="") as f:
        writer=csv.writer(f,lineterminator="\n")
        writer.writerow(["case","side","step","time_s","a_in_ml_s","a_out_ml_s","v_in_ml_s","v_out_ml_s",
                         "storage_ml_s","bed_residual_ml_s","max_segment_residual_ml_s"])
        writer.writerows(records)
    report["table_sha256"]=sha(table)
    record(out/"profiles.json",report)
    print("0D coupling rows",len(records))


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--input",type=Path,required=True)
    cli.add_argument("--out",type=Path,required=True)
    cli.add_argument("--flow",type=Path,default=ROOT/"examples/renal.csv")
    args=cli.parse_args()
    run(args.input,args.out,args.flow)
