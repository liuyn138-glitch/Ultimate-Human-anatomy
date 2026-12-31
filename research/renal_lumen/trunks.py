"""Local single-vessel hypotheses. No connectivity, thickness or boundary values inferred."""
from dataclasses import dataclass
import json
from pathlib import Path

import numpy as np
from hh.atlas import ROI
from .cuts import section, clip
from .rings import Section, Track, loft, polygon, transport
from .surfaces import disk, require, unit
from .intersections import relation, screen

GUIDES = Path(__file__).with_name("trunk-guides.json")
TARGETS = dict(LRA="FJ2046", RRA="FJ2038", LRV="FJ3477", RRV="FJ3577")
ROLES = ("IN", "OUT")
N, STATIONS, SCALE = 96, 25, .85
FRAME = "BP3D-mm"


@dataclass
class Guide:
    name: str
    fj: str
    raw: np.ndarray
    trim: np.ndarray

    @property
    def axis(self):
        return unit(self.raw[1]-self.raw[0])

    def endpoints(self, trims=None):
        distances = self.trim if trims is None else np.asarray(trims, float)
        require(distances.shape==(2,) and np.isfinite(distances).all() and min(distances)>=0 and
                distances.sum() < np.linalg.norm(self.raw[1]-self.raw[0]), "invalid trim")
        return self.raw + (distances*[1.,-1.])[:,None]*self.axis


def read_guides(path=GUIDES):
    spec = json.loads(path.read_bytes())
    require(spec["schema"]=="healthhub.trunk-guides.v1" and spec["frame"]==FRAME and
            set(spec["segments"])==set(TARGETS), "unexpected specification")
    out={}
    for name, fj in TARGETS.items():
        data=spec["segments"][name]
        p=np.asarray(data["planes"],float)
        side=1 if name[0]=="L" else -1
        direction=1 if name[2]=="A" else -1
        require(data["fj"]==fj and p.shape==(2,3) and np.isfinite(p).all() and
                (side*p[:,0]>0).all() and side*direction*(p[1,0]-p[0,0])>0, "side or direction")
        g=Guide(name,fj,p,np.asarray(data["trim_mm"],float))
        g.endpoints()
        out[name]=g
    return out


def sections(mesh,ends,stations=STATIONS):
    p,q=ends
    require(isinstance(stations,int) and 2<=stations<=1000, "station count")
    tr=Track.create(np.linspace(p,q,stations),np.tile(q-p,(stations,1)))
    loops=[section(mesh,pos,t) for pos,t in zip(tr.origins,tr.tangents,strict=True)]
    seq=[Section(i,(ring.xyz-tr.origins[i])@tr.basis[i].T) for i,ring in enumerate(loops)]
    return tr,seq,loops


def trace_record(ring,origin):
    return dict(plane_origin_mm=origin.tolist(), area_mm2=ring.area, centroid_mm=ring.center.tolist(),
                coordinates_mm=ring.xyz.tolist(), source_edges=ring.edges, fractions=ring.fractions,
                source_face_to_next=ring.triangles)


def cap_geometry(x,part):
    indices,inv=np.unique(part,return_inverse=True)
    ring,n,c,a,m=disk(x[indices],inv.reshape(-1,3))
    require(m["relative_nonplanarity"]<1e-9 and m["min_normal_cosine"]>1-1e-9,"nonplanar cap")
    return indices[ring],n,c,a


def describe_port(g,role,x,part,source,origin):
    require(role in ROLES,"unknown role")
    ring,n,c,a=cap_geometry(x,part)
    sign=-1 if role=="IN" else 1
    require(n@g.axis*sign>1-1.e-10 and abs((c-origin)@n)<1e-9,"port orientation or plane")
    fma,structure=ROI[g.fj]
    r=dict(port_id=g.name+"_"+role,side=g.name[0],structure=structure,fj=g.fj,fma=fma,
           zone=ROLES.index(role)+1,role=role,outward_normal=n.tolist(),
           nominal_flux_sign=sign,centroid_mm=c.tolist(),area_mm2=a,ring_indices=ring.tolist(),
           area_ratio=a/source.area, source=trace_record(source,origin))
    return r


def sweep(mesh, port, tangent):
    """Single-plane sensitivity only. No acceptance of an entire moved segment."""
    s=port["source"]
    p=np.array(s["centroid_mm"])
    x,y=transport(tangent[None])[0]
    for mode,basis,values in [("shift_mm",None,(-2,-1,-.5,.5,1,2)),
                              ("tilt_u_deg",x,(-10,-5,5,10)),("tilt_v_deg",y,(-10,-5,5,10))]:
        for amount in values:
            if basis is None:
                origin,t=p+amount*tangent,tangent
            else:
                a=np.deg2rad(amount)
                origin,t=p,np.cos(a)*tangent+np.sin(a)*basis
            row=dict(port_id=port["port_id"],mode=mode,value=amount,
                     origin_mm=origin.tolist(),axis=t.tolist())
            try:
                ring=section(mesh,origin,t)
            except ValueError as e:
                row.update(valid=False,reason=str(e))
            else:
                row.update(valid=True,area_mm2=ring.area,relative_change=ring.area/s["area_mm2"]-1,
                           centroid_mm=ring.center.tolist(),coordinates_mm=ring.xyz.tolist())
            yield row


def evaluate(x,parts,g,roi):
    target=x,np.vstack(parts)
    hit=screen(*target)
    if hit:
        return dict(eligible=False,self_hits=hit,relations={})
    results={}
    for fj,m in roi.items():
        results[fj]=relation(target,(m.xyz,m.faces))
    ok=all(r["state"]==("first_inside_second" if key==g.fj else "separate")
           for key,r in results.items())
    return dict(eligible=ok,self_hits=hit,relations=results)


def describe_resolution(mesh,ends,stations,n,scale):
    tr,seq,loops=sections(mesh,ends,stations)
    x,parts,m=loft(tr,seq,n,scale)
    errors=[]
    for k,r in enumerate(loops):
        ring=x[n*k:n*(k+1)]
        a,c=polygon((ring-r.center)@tr.basis[k].T)
        errors.append([a/r.area/scale**2-1,float(np.linalg.norm(c))])
    return x,parts,loops,dict(stations=stations,ring_samples=n,scale=scale,
            peak_relative_area_sampling_error=max(abs(a[0]) for a in errors),
            peak_centroid_error_mm=max(a[1] for a in errors),**m)


def run_segment(g,roi):
    mesh=roi[g.fj]
    ends=g.endpoints()
    records=[]
    ref,faces,source,metrics=clip(mesh,*ends)
    require(not screen(ref,np.vstack(faces)),"reference self-contact")
    # Untrimmed setups and unit-scale controls are retained, including rejected meshes.
    plans=[("retained", ends, k,n,s) for (k,n,s) in
           [(7,24,1.),(13,48,1.),(25,96,1.),(49,192,1.),(25,96,.7),(25,96,.85)]]
    if g.trim.any():
        plans.extend(("untrimmed",g.raw,25,96,s) for s in (.7,.85,1.))
    selected=None
    for label,p,k,n,s in plans:
        x,parts,loops,m=describe_resolution(mesh,p,k,n,s)
        base=metrics if label=="retained" else clip(mesh,*p)[-1]
        m.update(window=label,reference_mm3=base["signed_volume"],
                 relative_volume_sampling_error=m["signed_volume"]/s**2/base["signed_volume"]-1)
        # All final density meshes get the full set of cross-structure tests.
        if k==STATIONS and n==N:
            m["screen"]=evaluate(x,parts,g,roi)
        else:
            m["self_hits"]=screen(x,np.vstack(parts))
        records.append(m)
        if label=="retained" and (k,n,s)==(STATIONS,N,SCALE):
            require(m["screen"]["eligible"],"selected domain violates geometry conditions")
            selected=x,parts,loops,m
    x,parts,loops,m=selected
    ports=[describe_port(g,role,x,parts[i+1],loops[k],ends[i])
           for i,(k,role) in enumerate(zip([0,-1],ROLES,strict=True))]
    traces=[trace_record(r,o) for r,o in zip(loops,np.linspace(*ends,STATIONS),strict=True)]
    perturb=[r for port in ports for r in sweep(mesh,port,g.axis)]
    report=dict(id=g.name,fj=g.fj,axis=g.axis.tolist(),trim_mm=g.trim.tolist(),
                length_mm=float(np.linalg.norm(ends[1]-ends[0])),reference=metrics,experiments=records,
                proxy=m,ports=ports)
    return report, traces, perturb, (ref,faces,source), (x,parts)


def trim_trials(g,roi):
    if not g.trim.any():
        return []
    other,which,step,count=("FJ1932",1,.5,10) if g.name=="LRV" else ("FJ3578",0,.25,10)
    records=[]
    for i in range(count+1):
        trims=np.zeros(2)
        trims[which]=i*step
        t,sections_2d,_=sections(roi[g.fj],g.endpoints(trims),13)
        for scale in (.7,.85,1.):
            x,p,m=loft(t,sections_2d,48,scale)
            target=x,np.vstack(p)
            r=roi[other]
            # Exploratory check against a single known conflict. Only use intersection counts here.
            state=relation(target,(r.xyz,r.faces))
            records.append(dict(segment=g.name,other=other,trim_mm=trims.tolist(),
                                scale=scale,stations=13,ring_samples=48,**state))
    return records
