"""Small tagged PolyData exchange files and conservative read-back for this project."""
from pathlib import Path
import xml.etree.ElementTree as ET
import numpy as np

from .surfaces import require, measure_closed
from .vtp import xml


def tagged(path,x,parts,source=None):
    """Zone 0 wall, 1 inlet, 2 outlet. SourceFaceID=0 means synthetic."""
    f=np.vstack(parts)
    measure_closed(x,f)
    zones=np.repeat(np.arange(3),[len(a) for a in parts])
    provenance=np.zeros(len(f),dtype=np.int64)
    if source is not None:
        require(len(source)==len(parts[0]) and min(source)>0,"missing provenance")
        provenance[:len(source)]=source
    root=ET.Element("VTKFile",type="PolyData",version="0.1",byte_order="LittleEndian")
    poly=ET.SubElement(root,"PolyData")
    p=ET.SubElement(poly,"Piece",NumberOfPoints=str(len(x)),NumberOfVerts="0",NumberOfLines="0",
                    NumberOfStrips="0",NumberOfPolys=str(len(f)))

    def array(group,name,values,kind="Int32"):
        a=ET.SubElement(group,"DataArray",type=kind,Name=name,format="ascii",
                        NumberOfComponents=str(values.shape[1] if values.ndim==2 else 1))
        a.text=" ".join(map(str,values.ravel().tolist()))

    data=ET.SubElement(p,"CellData",Scalars="Zone")
    array(data,"Zone",zones)
    array(data,"SourceFaceID",provenance)
    array(ET.SubElement(p,"Points"),"Points",x,"Float64")
    polys=ET.SubElement(p,"Polys")
    array(polys,"connectivity",f.ravel())
    array(polys,"offsets",3*np.arange(1,len(f)+1))
    with Path(path).open("xb") as file:
        ET.ElementTree(root).write(file,encoding="utf-8",xml_declaration=True)
    a,b,c,d=load_tagged(path)
    require(all(np.array_equal(u,v) for u,v in zip((x,f,zones,provenance),(a,b,c,d),strict=True)),
            "inexact VTP round trip")


def load_tagged(path):
    root=xml(Path(path))
    require(root.tag=="VTKFile" and root.get("type")=="PolyData" and len(root)==1
            and root[0].tag=="PolyData" and len(root[0])==1 and root[0][0].tag=="Piece","invalid VTP")
    p=root[0][0]
    n,m=int(p.attrib["NumberOfPoints"]),int(p.attrib["NumberOfPolys"])
    require(3<=n<=200000 and 1<=m<=400000 and
            all(p.get("NumberOf"+k)=="0" for k in ("Verts","Strips","Lines")) and
            len(p)==3 and len(p.findall(".//DataArray"))==5,"unexpected mesh or fields")

    def get(group,name,count,real=False):
        fields=p.findall(f"{group}/DataArray[@Name='{name}']")
        require(len(fields)==1 and fields[0].get("format")=="ascii" and
                fields[0].get("type")==("Float64" if real else "Int32") and
                fields[0].get("NumberOfComponents")==("3" if real else "1"),"invalid array "+name)
        words=(fields[0].text or "").split()
        require(len(words)==count,"unexpected data length "+name)
        a=np.array(words,dtype=np.float64 if real else np.int64)
        require(np.isfinite(a).all(),"nonfinite field")
        return a

    x=get("Points","Points",3*n,True).reshape(-1,3)
    f=get("Polys","connectivity",3*m).reshape(-1,3)
    require(np.array_equal(get("Polys","offsets",m),3*np.arange(1,m+1)),"invalid offsets")
    z=get("CellData","Zone",m)
    source=get("CellData","SourceFaceID",m)
    require(np.array_equal(np.unique(z),[0,1,2]) and np.all(np.diff(z)>=0) and
            (source>=0).all() and (source[z!=0]==0).all(),"invalid zones or provenance")
    measure_closed(x,f)
    return x,f,z,source
