"""Independent planar P1 profile templates, without any 3D or physiological closure."""
from dataclasses import dataclass
from pathlib import Path
import csv
import hashlib

import numpy as np
from .surfaces import require, unit, vectors
from .rings import cross2, transport

FLOW_SHA="c1444189775284e3ae5702209d6a04e15e93209473450f51e2c2e346c8c8ee38"
CASES=("symmetric","left_rp_x2")


def read_cycle(path):
    raw=Path(path).read_bytes().replace(b"\r\n",b"\n")
    require(hashlib.sha256(raw).hexdigest()==FLOW_SHA,"waveform does not match the v0.1.0 example")
    tables={}
    for row in csv.DictReader(raw.decode("ascii").splitlines()):
        key=row["case"],row["side"]
        values=tables.setdefault(key,[])
        require(int(row["step"])==len(values)+1 and
                abs(float(row["time_s"])-(len(values)+1)/240)<1e-12,"time axis")
        values.append([float(row[key]) for key in ("qin_ml_s","qout_ml_s","storage_ml_s")])
    require(set(tables)=={(c,k) for c in CASES for k in ["L","R"]} and
            all(len(t)==240 for t in tables.values()),"incomplete cases")
    return {k:np.array(v) for k,v in tables.items()}


@dataclass
class Patch:
    xy: np.ndarray
    f: np.ndarray
    rim: np.ndarray

    @classmethod
    def fan(cls,ring):
        n=len(ring)
        i=np.arange(1,n+1)
        return cls(np.vstack(([0.,0.],ring)),np.column_stack((np.zeros(n,int),i,np.roll(i,-1))),i)

    def refine(self):
        """Conforming one-to-four refinement. Retain exactly the same polygon and vertex order."""
        p,f=self.xy,self.f
        n=len(p)
        end=np.roll(f,-1,axis=1)
        codes=np.minimum(f,end)*n+np.maximum(f,end)
        keys,idx=np.unique(codes,return_inverse=True)
        mid=(p[keys//n]+p[keys%n])/2
        ids=idx.reshape(-1,3)+n
        tri=np.vstack([np.column_stack((f[:,i],ids[:,i],ids[:,i-1])) for i in range(3)]+[ids])
        a,b=self.rim,np.roll(self.rim,-1)
        edges=np.minimum(a,b)*n+np.maximum(a,b)
        sel=np.searchsorted(keys,edges)
        require(np.array_equal(keys[sel],edges),"unknown rim edge")
        return Patch(np.vstack((p,mid)),tri,np.column_stack((a,sel+n)).ravel())

    def elements(self):
        corners=self.xy[self.f]
        a,b,c=corners.transpose(1,0,2)
        areas=cross2(b-a,c-a)/2
        require(np.isfinite(areas).all() and areas.min()>0,"inverted or degenerate element")
        opposite=np.roll(corners,1,axis=1)-np.roll(corners,-1,axis=1)
        grads=opposite[:,:,::-1]*np.array([-1.,1.])/(2*areas[:,None,None])
        return areas,grads


def solve(patch,boundary=None):
    """Solve -Laplace(phi)=1 in mm coordinates with a prescribed Dirichlet trace."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.linalg import spsolve
    xy,f,rim=patch.xy,patch.f,patch.rim
    area,grad=patch.elements()
    local=(grad@np.transpose(grad,(0,2,1)))*area[:,None,None]
    n=len(xy)
    rows=np.repeat(f,3,axis=1).ravel()
    cols=np.tile(f,(1,3)).ravel()
    K=coo_matrix((local.ravel(),(rows,cols)),shape=(n,n)).tocsr()
    load=np.bincount(f.ravel(),weights=np.repeat(area/3,3),minlength=n)
    phi=np.zeros(n)
    if boundary is not None:
        phi[rim]=boundary(xy[rim])
    free=np.ones(n,dtype=bool)
    free[rim]=False
    require(free.any(),"no interior unknowns")
    phi[free]=spsolve(K[free][:,free],(load-K@phi)[free])
    residual=K@phi-load
    integral=float(load@phi)
    reaction=float(abs(residual[rim].sum()+area.sum())/area.sum())
    algebraic=float(np.linalg.norm(residual[free],ord=np.inf)/np.max(load[free]))
    energy=float(abs(phi@K.dot(phi)/integral-1)) if boundary is None and integral>0 else None
    require(np.isfinite(phi).all() and integral>0 and max(reaction,algebraic)<1e-7,"P1 residual")
    if boundary is None:
        require(energy<1e-8 and np.min(phi)>=-1e-10 and np.max(abs(phi[rim]))==0,"profile quality")
    return phi,dict(vertices=n,triangles=len(f),rim_nodes=len(rim),area_mm2=float(area.sum()),
                    integral_mm4=integral,peak_to_mean=float(phi.max()*area.sum()/integral),
                    free_residual_relative=algebraic,reaction_residual_relative=reaction,
                    energy_residual_relative=energy)


def exact_value(xy,r=1.):
    return (r*r-np.sum(xy*xy,axis=-1))/4


def manufactured_error(patch,phi):
    """Duffy transformation, 3x3 Gauss product integrates squared quadratic error exactly."""
    a,g=patch.elements()
    d=np.einsum("ij,ijk->ik",phi[patch.f],g)
    corners=patch.xy[patch.f]
    ll=hh=0.
    nodes,w=np.polynomial.legendre.leggauss(3)
    for s,u in zip((nodes+1)/2,w/2):
        for t,v in zip((nodes+1)/2,w/2):
            bary=np.array([1-s,s*(1-t),s*t])
            xy=np.einsum("ijk,j->ik",corners,bary)
            ll+=2*s*u*v*np.sum(a*(phi[patch.f]@bary-exact_value(xy))**2)
            hh+=2*s*u*v*np.sum(a*np.sum((d+xy/2)**2,axis=1))
    return dict(l2=float(np.sqrt(ll)),h1_seminorm=float(np.sqrt(hh)))


def signed_integral(x,f,velocity):
    """Integrate a P1 vector field in mm/s using oriented triangles. Return mL/s."""
    require(x.shape==velocity.shape and np.isfinite(velocity).all(),"velocity shape or finiteness")
    return float(np.einsum("ij,ij->",vectors(x,f),velocity[f].mean(1))/1000)

def disk_flux(n,radius=2.,peak=150.):
    """Analytic profile on a regular polygon inscribed in a disk. Velocities in mm/s."""
    require(type(n) is int and 3<=n<=100000 and np.isfinite([radius,peak]).all() and
            radius>0 and peak>0,"manufactured case")
    theta=2*np.pi/n
    a=np.arange(n)*theta
    p=Patch.fan(radius*np.column_stack((np.cos(a),np.sin(a))))
    x=np.column_stack((p.xy,np.zeros(len(p.xy))))
    tri=x[p.f]
    mid=(tri+np.roll(tri,1,axis=1))*.5
    speed=peak*(1-np.sum(mid**2,axis=2)/radius**2)
    ans=[]
    for sign in (-1,1):
        q=p.f if sign==1 else p.f[:,::-1]
        ans.append(float(vectors(x,q)[:,2]@speed.mean(1)/1000))
    # Each fan triangle has mean squared radius R^2 (2+cos(theta))/6.
    area=.5*n*radius**2*np.sin(theta)
    polygon=area*peak*(4-np.cos(theta))/6000
    circle=np.pi*radius**2*peak/2000
    require(max(abs(ans[0]+polygon),abs(ans[1]-polygon))<1e-11*circle,"analytic flux")
    return dict(n=n,radius_mm=radius,peak_mm_s=peak,polygon_ml_s=float(polygon),circle_ml_s=circle,
                in_ml_s=ans[0],out_ml_s=ans[1],relative_to_disk=float(abs(ans[1]/circle-1)))


def templates(points,port,levels=6):
    """Each refinement uses the same fixed cap and the same flux convention."""
    require(1<=levels<=7,"refinement levels")
    c=np.array(port["centroid_mm"])
    n=unit(np.array(port["outward_normal"]))
    basis=transport(n[None])[0]
    ring=points[port["ring_indices"]]-c
    require(np.max(abs(ring@n))<1e-9,"nonplanar port")
    patch=Patch.fan(ring@basis.T)
    for level in range(levels):
        if level:
            patch=patch.refine()
        phi,info=solve(patch)
        require(abs(info["area_mm2"]/port["area_mm2"]-1)<1e-10,"wrong area")
        x=c+patch.xy@basis
        axis=port["nominal_flux_sign"]*n
        vel=(phi*1000/info["integral_mm4"])[:,None]*axis
        signed=signed_integral(x,patch.f,vel)
        require(abs(signed-port["nominal_flux_sign"])<1e-9,"profile quadrature")
        yield (x,patch.f,phi,vel),dict(level=level,signed_unit_flow_ml_s=signed,**info)


def replay(data,cycle,gains):
    """Flux transfer only. Each short rigid segment has equal inflow and outflow magnitude."""
    summary={}
    records=[]
    for case in CASES:
        for side in ("L","R"):
            rows=cycle[case,side]
            out=dict()
            for s in data["segments"]:
                if not s["id"].startswith(side):
                    continue
                channel=s["id"][-1]
                col={"A":0,"V":1}[channel]
                left,right=s["ports"]
                a=rows[:,col]*gains[left["port_id"]]
                b=rows[:,col]*gains[right["port_id"]]
                require(np.max(abs(a+rows[:,col]))<1e-8 and np.max(abs(b-rows[:,col]))<1e-8,
                        "waveform, sign or unit mismatch")
                out[channel]=a,b
            arterial,venous=out["A"],out["V"]
            bed=arterial[1]+venous[0]-rows[:,2]
            seg=np.maximum(abs(sum(arterial)),abs(sum(venous)))
            require(np.max(abs(bed))<1e-8 and np.max(seg)<1e-8,"flux balance")
            summary[case+"_"+side]=dict(a_out_mean_ml_s=float(np.mean(arterial[1])),
                v_in_mean_ml_s=float(np.mean(venous[0])),storage_peak_abs_ml_s=float(max(abs(rows[:,2]))),
                segment_peak_abs_residual_ml_s=float(max(seg)),bed_peak_abs_residual_ml_s=float(max(abs(bed))))
            for k in range(len(rows)):
                records.append([case,side,k+1,(k+1)/240,arterial[0][k],arterial[1][k],
                                venous[0][k],venous[1][k],rows[k,2],bed[k],seg[k]])
    return summary,records
