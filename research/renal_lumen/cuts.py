"""Trace planes through the atlas surface by shared edge IDs. Units are native millimetres."""
from dataclasses import dataclass
import json
from pathlib import Path
from zipfile import ZipFile
import numpy as np
from hh.atlas import ARCHIVE, ROI, EXPECTED, read_obj, members, sha
from .surfaces import cycles, measure_closed, unit, require, ring_vector
from .rings import polygon, simple, transport
from tools.cross_surfaces import decimal_points

ROOT=Path(__file__).resolve().parents[2]


@dataclass
class Mesh:
    fj:str
    xyz:np.ndarray
    faces:np.ndarray
    raw_ids:np.ndarray


@dataclass
class Loop:
    xyz:np.ndarray
    edges:list
    fractions:list
    triangles:list
    area:float
    center:np.ndarray


def read_atlas(raw):
    """Read unchanged reference geometry, merge identical positions per FJ only.

    Every canonical vertex retains the first matching 1-based OBJ v index. Face
    ordering is unchanged, so 1-based local face identifiers are traceable too.
    """
    locked=json.loads((ROOT/"reports/codex/sources.lock.json").read_bytes())[ARCHIVE]
    path=Path(raw)/ARCHIVE
    require(path.stat().st_size==locked["bytes"] and sha(path)==locked["sha256"],"unverified archive")
    meshes={}
    with ZipFile(path) as z:
        entries=members(z)
        require(len(entries)==EXPECTED and ROI.keys()<=entries.keys(),"missing atlas reference")
        for fj in ROI:
            lines=z.read(entries[fj]).splitlines()
            xyz,faces=read_obj(lines)
            require(all(len(f)==3 for f in faces),"expected triangles")
            lattice=decimal_points(lines,xyz)
            _,first,index=np.unique(lattice,axis=0,return_index=True,return_inverse=True)
            p=np.asarray(xyz)[first]
            require(np.array_equal(p[index.ravel()],xyz) and len(np.unique(p,axis=0))==len(p),
                    "source positions are not representable distinctly")
            f=index.ravel()[np.asarray(faces)]
            measure_closed(p,f)
            meshes[fj]=Mesh(fj,p,f,first+1)
    return meshes


def cut(mesh,origin,direction):
    """Return all oriented transverse section loops. Never choose a loop by proximity."""
    p,f=mesh.xyz,mesh.faces
    n=unit(np.asarray(direction,dtype=float))
    c=np.asarray(origin,dtype=float)
    require(c.shape==n.shape==(3,) and np.isfinite(c).all(),"invalid plane")
    d=(p-c)@n
    eps=1e-10*max(float(np.ptp(p,axis=0).max()),1.)
    require(np.min(abs(d))>eps,"ambiguous plane through a vertex")
    sign=d[f]>0
    indices=np.flatnonzero(np.any(sign,axis=1)&~np.all(sign,axis=1))
    if not len(indices):
        return []
    # A source triangle has one positive-to-negative and one negative-to-positive
    # edge. In outward winding these are the start and end of the +n ring segment.
    directed=[]
    witness={}
    for i in indices.tolist():
        tri=f[i].tolist()
        a,b=None,None
        for x,y in zip(tri,tri[1:]+tri[:1]):
            key=(min(x,y),max(x,y))
            if d[x]>0>d[y]:
                a=key
            elif d[x]<0<d[y]:
                b=key
        require(a is not None and b is not None and a not in witness,"non-unique cut edge")
        directed.append((a,b))
        witness[a]=i+1
    basis=transport(n[None])[0]
    result=[]
    for ring in cycles(directed):
        a,b=np.asarray(ring).T
        r=d[a]/(d[a]-d[b])
        require(np.all((r>0)&(r<1)),"not an interior intersection")
        x=p[a]+(p[b]-p[a])*r[:,None]
        require(np.max(abs((x-c)@n))<eps,"off plane")
        xy=(x-c)@basis.T
        simple(xy)
        area,pos=polygon(xy)
        require(abs(area-ring_vector(x)@n)<abs(area)*1e-9,"inconsistent polygon area")
        result.append(Loop(x,np.column_stack((mesh.raw_ids[a],mesh.raw_ids[b])).tolist(),r.tolist(),
                           [witness[k] for k in ring],area,c+pos@basis))
    return result


def section(mesh,origin,direction):
    loops=cut(mesh,origin,direction)
    require(len(loops)==1,"expected one and only one section")
    require(loops[0].area>0,"inward ring")
    return loops[0]


def clip(mesh,start,end):
    """Exact wall segments between the two parallel reference planes.

    This is a subdivision of the original triangles. IDs are shared only by
    source vertex or source edge and cut ID. No tolerance-based welding.
    """
    start,end=np.asarray(start,dtype=float),np.asarray(end,dtype=float)
    n=unit(end-start)
    rings=[section(mesh,p,n) for p in (start,end)]
    length=float((end-start)@n)
    s=(mesh.xyz-start)@n
    keep=(s>0)&(s<length)
    local=np.cumsum(keep)-1
    pts=[mesh.xyz[keep]]
    offset=int(keep.sum())
    crossing={}
    caps=[]
    for k,ring in enumerate(rings):
        pts.append(ring.xyz)
        for i,pair in enumerate(ring.edges):
            crossing[k,*pair]=offset+i
        count=len(ring.edges)
        fan=[]
        for i in range(count):
            a,b=i,(i+1)%count
            if k==0:
                a,b=b,a
            fan.append((offset+count,offset+a,offset+b))
        caps.append(np.array(fan))
        pts.append(ring.center[None])
        offset+=count+1
    v=np.vstack(pts)
    walls=[]
    source=[]
    for i,tri in enumerate(mesh.faces.tolist()):
        clipped=[]
        for a,b in zip(tri,tri[1:]+tri[:1]):
            if keep[a]:
                clipped.append(int(local[a]))
            u,w=min(a,b),max(a,b)
            edge=mesh.raw_ids[u],mesh.raw_ids[w]
            order=(0,1) if s[a]<s[b] else (1,0)
            for k in order:
                t=crossing.get((k,*edge))
                if t is not None:
                    clipped.append(t)
        for j in range(1,len(clipped)-1):
            walls.append((clipped[0],clipped[j],clipped[j+1]))
            source.append(i+1)
    faces=(np.asarray(walls,dtype=np.int64),*caps)
    result=measure_closed(v,np.vstack(faces))
    from .surfaces import disk
    for cap,loop,sign in zip(caps,rings,(-1,1)):
        index,inv=np.unique(cap,return_inverse=True)
        _,normal,center,area,_=disk(v[index],inv.reshape(-1,3))
        require(normal@n*sign>1-1e-10 and abs(area/loop.area-1)<1e-10 and
                np.linalg.norm(center-loop.center)<1e-9,"wall cap disagrees with traced section")
    return v,faces,source,result
