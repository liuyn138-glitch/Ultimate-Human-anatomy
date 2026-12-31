"""Reopen tagged surfaces with VTK, recut raw OBJ triangles, check lineage and integrate volume."""
import argparse
from pathlib import Path
import sys
from zipfile import ZipFile

import numpy as np
from vtkmodules.vtkCommonCore import vtkPoints, vtkVersion
from vtkmodules.vtkCommonDataModel import vtkCellArray, vtkPlane, vtkPolyData
from vtkmodules.vtkCommonExecutionModel import vtkAlgorithm
from vtkmodules.vtkFiltersCore import vtkCutter, vtkFeatureEdges, vtkMassProperties
from vtkmodules.vtkIOXML import vtkXMLPolyDataReader
from vtkmodules.util.numpy_support import vtk_to_numpy, numpy_to_vtk, numpy_to_vtkIdTypeArray

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from hh.atlas import ARCHIVE, sha
from research.renal_lumen.ports import load, read, record
from research.renal_lumen.surfaces import require


def vtk_read(path,mesh):
    reader=vtkXMLPolyDataReader()
    reader.SetFileName(str(path))
    reader.Update()
    poly=reader.GetOutput()
    x,f,z,src=mesh
    require(reader.GetErrorCode()==0 and poly.GetNumberOfCells()==len(f),"VTK reader")
    actual=[poly.GetPoints().GetData(),poly.GetPolys().GetConnectivityArray(),
            poly.GetPolys().GetOffsetsArray(),poly.GetCellData().GetScalars(),
            poly.GetCellData().GetArray("SourceFaceID")]
    for a,b in zip(actual,[x,f.ravel(),np.arange(len(f)+1)*3,z,src],strict=True):
        require(np.array_equal(vtk_to_numpy(a),b),"VTK arrays differ")
    edges=vtkFeatureEdges()
    edges.SetInputData(poly)
    edges.BoundaryEdgesOn()
    edges.NonManifoldEdgesOn()
    edges.ManifoldEdgesOff()
    edges.FeatureEdgesOff()
    edges.Update()
    require(edges.GetOutput().GetNumberOfCells()==0,"open or nonmanifold surface")
    mass=vtkMassProperties()
    mass.SetInputData(poly)
    mass.Update()
    return mass.GetVolume(),mass.GetSurfaceArea()


def original(archive,fj):
    items=[p for p in archive.namelist() if Path(p).name==fj+".obj"]
    require(len(items)==1,"OBJ identity")
    p,t=[],[]
    for line in archive.read(items[0]).decode("ascii").splitlines():
        a=line.split()
        if a[:1]==["v"]:
            p.append(list(map(float,a[1:4])))
        if a[:1]==["f"]:
            t.append([int(u.split("/")[0])-1 for u in a[1:]])
    x=np.array(p)
    f=np.array(t,dtype=np.int64)
    require(f.shape[1]==3 and f.min()>=0 and f.max()<len(x),"original index")
    # The raw OBJ uses multiple indices at coincident seam positions. Let VTK
    # see one point per identical triple, without merging any near-neighbours.
    table={}
    ids=np.array([table.setdefault(tuple(point),len(table)) for point in x],np.int64)
    v=vtkPoints()
    v.SetData(numpy_to_vtk(np.asarray(list(table)),deep=True))
    c=vtkCellArray()
    c.SetData(numpy_to_vtkIdTypeArray(np.arange(len(f)+1,dtype=np.int64)*3,deep=True),
              numpy_to_vtkIdTypeArray(ids[f].ravel(),deep=True))
    poly=vtkPolyData()
    poly.SetPoints(v)
    poly.SetPolys(c)
    return x,f,poly


def recut(poly,origin,axis):
    plane=vtkPlane()
    plane.SetOrigin(*origin)
    plane.SetNormal(*axis)
    slicer=vtkCutter()
    slicer.SetCutFunction(plane)
    slicer.SetInputData(poly)
    slicer.SetOutputPointsPrecision(vtkAlgorithm.DOUBLE_PRECISION)
    slicer.Update()
    result=slicer.GetOutput()
    require(result.GetNumberOfLines()>2,"empty recut")
    points=vtk_to_numpy(result.GetPoints().GetData()).copy()
    idx=vtk_to_numpy(result.GetLines().GetConnectivityArray()).reshape(-1,2)
    require(len(idx)==len(points)==result.GetNumberOfLines(),"VTK cut degree")
    # Order edges without relying on VTK's choice of winding.
    nb=[[] for _ in points]
    for a,b in idx:
        nb[a].append(b)
        nb[b].append(a)
    require(all(len(k)==2 for k in nb),"VTK cut graph")
    chain=[0,nb[0][0]]
    while len(chain)<len(points):
        a,b=chain[-2:]
        u,v=nb[b]
        chain.append(u if u!=a else v)
    require(len(set(chain))==len(points) and 0 in nb[chain[-1]],"non-single loop")
    ring=points[chain]
    rel=ring-origin
    area=abs(np.sum(np.cross(rel[:-1],rel[1:]),axis=0)@axis+np.cross(rel[-1],rel[0])@axis)*.5
    return ring,float(area)


def check_lines(test,points):
    r=np.asarray(test["coordinates_mm"])
    require(r.shape==points.shape,"different cut lengths")
    diff=np.linalg.norm(r[:,None]-points[None],axis=2)
    ids=diff.argmin(1)
    n=len(r)
    edges=(np.roll(ids,-1)-ids)%n
    require((edges==1).all() or (edges==n-1).all(),"cut adjacency disagreement")
    require(diff.min(1).max()<1e-8,"cut disagrees with VTK")
    return float(diff.min(1).max())


def trace(test,x,f):
    positions=np.array(test["coordinates_mm"])
    edges=np.asarray(test["source_edges"])-1
    faces=np.asarray(test["source_face_to_next"])-1
    t=np.asarray(test["fractions"])[:,None]
    n=len(positions)
    require(edges.shape==(n,2) and faces.shape==(n,) and t.shape==(n,1) and
            edges.min()>=0 and edges.max()<len(x) and faces.min()>=0 and faces.max()<len(f)
            and ((t>0)&(t<1)).all(),"lineage dimensions")
    a,b=x[edges].transpose(1,0,2)
    require(np.linalg.norm(a*(1-t)+b*t-positions,axis=1).max()<1e-9,"bad interpolation")
    for k,id1 in enumerate(faces):
        vertices={tuple(p) for p in x[f[id1]]}
        e1,e2=({tuple(p) for p in x[edges[i]]} for i in (k,(k+1)%n))
        require(e1.issubset(vertices) and e2.issubset(vertices) and len(e1|e2)==3,"bad OBJ witness")


def wall_test(mesh,x,f):
    p,t,z,refs=mesh
    require(refs[z==0].max()<=len(f),"face range")
    for tri,index in zip(t[z==0],refs[z==0],strict=True):
        a,b,c=x[f[index-1]]
        basis=np.column_stack((b-a,c-a))
        coeff=np.linalg.lstsq(basis,(p[tri]-a).T,rcond=None)[0]
        residual=np.max(abs((basis@coeff).T+a-p[tri]))
        require(residual<1e-9 and coeff.min()>-1e-9 and coeff.sum(0).max()<=1+1e-9,
                "subdivision left source triangle")


def integrate(poly,x,start,axis,length):
    """On each vertex-free interval the cut vertices are affine and signed area is quadratic."""
    s=(x-start)@axis
    knots=np.unique(np.r_[0.,s[(s>0)&(s<length)],length])
    volume=0.
    for a,b in zip(knots[:-1],knots[1:],strict=True):
        for sign in (-1,1):
            t=(a+b)/2+sign*(b-a)/(2*np.sqrt(3))
            _,area=recut(poly,start+t*axis,axis)
            volume+=area*(b-a)*.5
    return volume,2*(len(knots)-1)

def verify(folder,raw):
    data,meshes=load(folder)
    traces=read(folder/"traces.json")
    trials=read(folder/"plane-tests.json")
    require(sha(raw/ARCHIVE)==data["source"]["sha256"],"wrong OBJ package")
    summary=dict(ports_sha256=sha(folder/"ports.json"),vtk=vtkVersion.GetVTKVersion(),segments=[])
    with ZipFile(raw/ARCHIVE) as archive:
        for s in data["segments"]:
            name=s["id"]
            x,f,poly=original(archive,s["fj"])
            row=dict(id=name)
            for key in ("reference","proxy"):
                volume,area=vtk_read(folder/f"{name}-{key}.vtp",meshes[name,key])
                dv=abs(volume/s[key]["signed_volume"]-1)
                da=abs(area/s[key]["surface_area"]-1)
                require(max(dv,da)<1e-8,"VTK mass disagreement")
                row[key]=dict(volume_mm3=volume,area_mm2=area,volume_rel_error=dv,area_rel_error=da)
            wall_test(meshes[name,"reference"],x,f)
            axis=np.array(s["axis"])
            start=np.array(s["ports"][0]["source"]["plane_origin_mm"])
            p=traces[name]
            require(len(p)==data["stations"] and p[0]==s["ports"][0]["source"]
                    and p[-1]==s["ports"][1]["source"],"wrong trace sequence")
            errors=[]
            for i,v in enumerate(p):
                origin=start+s["length_mm"]*i/(len(p)-1)*axis
                require(np.linalg.norm(origin-v["plane_origin_mm"])<1e-9,"station mismatch")
                pts,area=recut(poly,origin,axis)
                trace(v,x,f)
                errors.append((check_lines(v,pts),abs(area-v["area_mm2"])))
            tests=[q for q in trials if q["port_id"].startswith(name+"_") and q["valid"]]
            for q in tests:
                pts,area=recut(poly,np.array(q["origin_mm"]),np.array(q["axis"]))
                errors.append((check_lines(q,pts),abs(area-q["area_mm2"])))
            require(len(tests)==28 and max(v for u,v in errors)<1e-8,"plane recut failed")
            volume,n=integrate(poly,x,start,axis,s["length_mm"])
            dv=abs(volume/s["reference"]["signed_volume"]-1)
            require(dv<1e-9,"area integration")
            row.update(traced_edges=sum(len(v["source_edges"]) for v in p),original_stations=len(p),
                       perturbed_planes=len(tests),max_recut_mm=max(u for u,v in errors),
                       max_area_change_mm2=max(v for u,v in errors),quadrature_planes=n,
                       integrated_mm3=float(volume),integrated_rel_error=float(dv))
            summary["segments"].append(row)
    return summary


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--input",type=Path,required=True)
    cli.add_argument("--out",type=Path,required=True)
    cli.add_argument("--raw",type=Path,default=ROOT/"data/raw")
    args=cli.parse_args()
    v=verify(args.input,args.raw)
    record(args.out,v)
    print("VTK",v["vtk"],len(v["segments"]),"segments checked")


if __name__=="__main__":
    main()
