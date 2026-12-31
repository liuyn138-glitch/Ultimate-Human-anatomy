"""Check GLB binary triangles in metres, then re-import with an independent Blender process."""
import json
from pathlib import Path
import struct
import sys
import bpy
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.ports_scene import descriptions
from research.renal_lumen.ports import record
from research.renal_lumen.surfaces import require, vectors, measure_closed, unit
from research.renal_lumen.intersections import screen, relation
from research.renal_lumen.cuts import read_atlas
from hh.atlas import CREDIT, sha


def direct(path):
    blob=path.read_bytes()
    magic,version,size,k,kind=struct.unpack_from("<4sIII4s",blob)
    require((magic,version,size,kind)==(b"glTF",2,len(blob),b"JSON"),"GLB header")
    doc=json.loads(blob[20:20+k])
    length,kind=struct.unpack_from("<I4s",blob,20+k)
    binary=blob[28+k:]
    require(kind==b"BIN\0" and len(binary)==length and
            len(doc["buffers"])==1 and not doc["buffers"][0].get("uri") and
            not any(doc.get(key) for key in ["images","textures","skins","animations","cameras"]) and
            CREDIT in doc["asset"]["copyright"] and len(doc["meshes"])==len(doc["nodes"])==20 and
            sorted(doc["scenes"][doc["scene"]]["nodes"])==list(range(20)),"static credited GLB")

    def get(idx):
        a=doc["accessors"][idx]
        view=doc["bufferViews"][a["bufferView"]]
        require(view["buffer"]==0 and not view.get("byteStride") and not a.get("sparse"),"layout")
        count=a["count"]*{"SCALAR":1,"VEC3":3}[a["type"]]
        dt={5123:"<u2",5125:"<u4",5126:"<f4"}[a["componentType"]]
        offset=view.get("byteOffset",0)+a.get("byteOffset",0)
        require(count*np.dtype(dt).itemsize==view["byteLength"],"view size")
        return np.frombuffer(binary,dtype=dt,offset=offset,count=count).reshape(-1,3)

    result={}
    for node in doc["nodes"]:
        name=node["name"]
        require(name not in result and not set(node).intersection(
                {"matrix","translation","rotation","scale","children"}),"hierarchy or duplicate")
        primitive,=doc["meshes"][node["mesh"]]["primitives"]
        require(primitive.get("mode",4)==4,"triangle encoding")
        gl=get(primitive["attributes"]["POSITION"])
        x=gl[:,[0,2,1]].copy()
        x[:,1]*=-1
        f=get(primitive["indices"]).astype(np.int64)
        result[name]=x,f,node["extras"]
    return result


def reopened(path):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    require("FINISHED" in bpy.ops.import_scene.gltf(filepath=str(path),merge_vertices=False),"import")
    result={}
    for o in bpy.context.scene.objects:
        require(o.type=="MESH" and o.name not in result and
                np.array_equal(o.matrix_world,np.eye(4)),"non-identity after import")
        x=np.array([v.co[:] for v in o.data.vertices],np.float32)
        f=np.array([p.vertices[:] for p in o.data.polygons],np.int64)
        result[o.name]=x,f,dict(o.items())
    return result


def labeled(part,coords,faces,props):
    for key,want in part.props.items():
        if isinstance(want,float):
            require(abs(props[key]-want)<1.e-5,"changed scalar "+key)
        else:
            require(props[key]==want,"changed identity "+key)
    target=part.x.astype(np.float32)*np.float32(.001)
    lut={tuple(p):i for i,p in enumerate(target)}
    require(len(lut)==len(target) and len(faces)==len(part.f),"float32 collapse or face count")
    ids=np.array([lut[tuple(p)] for p in coords])
    require(len(np.unique(ids))==len(target),"vertex loss")
    def canonical(tri):
        shifted=np.take_along_axis(tri,(np.argmin(tri,axis=1)[:,None]+np.arange(3))%3,axis=1)
        return shifted[np.lexsort(shifted.T[::-1])]
    require(np.array_equal(canonical(ids[faces]),canonical(part.f)),"winding or connectivity "+part.name)
    return target.astype(float)*1000

def check(path,folder,raw):
    parts=[p for p in descriptions(folder,raw) if p.group<3]
    opened=direct(path)
    imported=reopened(path)
    require(set(imported)==set(opened)=={p.name for p in parts},"GLB identifiers")
    worst=0.
    caps={}
    sets={}
    for p in parts:
        pos=labeled(p,*opened[p.name])
        require(np.array_equal(pos,labeled(p,*imported[p.name])),"raw and importer disagree")
        worst=max(worst,float(np.max(abs(pos-p.x))))
        if p.group<2:
            sets.setdefault(p.props["hh_segment"],[]).append(pos[p.f])
        if p.group==1:
            v=vectors(pos,p.f)
            a=float(np.linalg.norm(v,axis=1).sum())
            n=np.fromstring(p.props["hh_outward_bp3d"],sep=",")
            cosine=float(np.clip(unit(n)@unit(v.sum(0)),-1.,1.))
            drift=abs(a/p.props["hh_area_mm2"]-1)
            require(cosine>.999999 and (v@n>0).all() and drift<1e-4,"cap direction or area")
            caps[p.name]=dict(relative_area_change=drift,normal_cosine=cosine)
    require(worst<.001 and len(caps)==8,"GLB coordinates")
    roi=read_atlas(raw)
    checked={}
    for name,tri in sets.items():
        q,t=np.unique(np.concatenate(tri).reshape(-1,3),axis=0,return_inverse=True)
        f=t.reshape(-1,3)
        measure_closed(q,f)
        require(not screen(q,f),"rounded proxy self contact")
        fj=opened[name+"_IN"][2]["hh_source_fj"]
        for other,m in roi.items():
            r=relation((q,f),(m.xyz,m.faces))
            require(r["state"]==("first_inside_second" if fj==other else "separate"),"rounded conflict")
        for k in checked:
            require(relation((q,f),checked[k])["state"]=="separate","rounded pair conflict")
        checked[name]=q,f
    return dict(glb_sha256=sha(path),blender=bpy.app.version_string,meshes=len(parts),
                faces=sum(len(p.f) for p in parts),max_error_mm=worst,ports=caps,
                direct_and_blender_float32_exact=True,oriented_faces_match=True,proxy_source_checks=44,
                pair_checks=6,transform="G = 0.001 (X, Z, -Y) m from BodyParts3D mm")


if __name__=="__main__":
    mode,out,ports,raw=sys.argv[sys.argv.index("--")+1:]
    require(bpy.app.background and bpy.app.version[:2]==(5,3) and mode=="import","Blender 5.3.x")
    out=Path(out)
    data=check(out/"renal-ports.glb",Path(ports),Path(raw))
    record(out/"reimported.json",data)
    print("GLB",data["meshes"],"parts",data["faces"],"faces",data["max_error_mm"],"mm")
