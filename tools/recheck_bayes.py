"""Replay R2, then check it independently with impedance inversion, SVD and Gaussian cubature.

Only synthetic observations. No validation module or cloud simulation code is imported.
"""
import argparse
import json
import math
from pathlib import Path
import random
import sys

import numpy as np
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from hh.renal import cycle, Bed
from hh.atlas import sha
from tools.rcr_inverse import ensure, rate, gains, coefficients, impedance, inverse, bound, design

THETA=np.array([4.,8.,.12])
MEDIAN=np.array([3.,8.,.12])
SD=np.array([.5,.4,.5])
NOISE={"qin":.1,"qout":.1,"pc":1.}
PROFILE=(("qin",),("qin","qout"),("qout","pc"),("qout",))
PIN="7c3b5ab5e47ea6ef2d7ad734563610c932ca05477b41a2f7a83860b3bbfa8689"


def compare(a,b,path=""):
    if type(a) is float:
        ensure(type(b) is float and np.isfinite(b), "invalid value at "+path)
        yield abs(a-b),path
    elif type(a) is list:
        ensure(type(b) is list,"type mismatch")
        for i,(x,y) in enumerate(zip(a,b,strict=True)):
            yield from compare(x,y,path+"/"+str(i))
    elif type(a) is dict:
        ensure(type(b) is dict and a.keys()==b.keys(),"schema mismatch")
        for k in a:
            yield from compare(a[k],b[k],path+"/"+k)
    else:
        ensure(a==b and type(a)==type(b), "changed field at "+path)


def frequencies():
    rows=[]
    for n in (60,120,240,480):
        data=cycle(Bed(*THETA),n)[0]
        m,h=coefficients([row["qin_ml_s"] for row in data])
        dc,z=90/m,15/h[0]
        cont=inverse(dc,z,rate())
        disc=inverse(dc,z,rate(steps=n))
        rows.append(dict(steps=n,continuous_log_bias_x100=(100*np.log(cont/THETA)).tolist(),
                         relative_bias_percent=(100*(cont/THETA-1)).tolist(),
                         max_matched_abs_log_bias=float(abs(np.log(disc/THETA)).max())))
    return rows


def geometry_of_fisher():
    records=[]
    for signals in PROFILE:
        jac=design(THETA,signals)
        s=np.linalg.svd(jac,compute_uv=False)
        rank=int((s>s[0]*1e-10).sum())
        records.append(dict(signals=signals,rank=rank,
                            sd_log_x100=(100*bound(jac)).tolist() if rank==3 else None))
    return records


def sobol(n):
    # Tensor Gauss-Hermite on the three independent Gaussian log parameters.
    x,w=np.polynomial.hermite.hermgauss(n)
    w=w/np.sqrt(np.pi)
    z=np.array(np.meshgrid(x,x,x,indexing="ij"))
    v=MEDIAN[:,None,None,None]*np.exp(np.sqrt(2)*SD[:,None,None,None]*z)
    x0,x1=gains(v,0.),gains(v,rate())
    fields=[90*x0["qin"],15*abs(x1["qin"]),15*abs(x1["qout"]),90*x0["pc"]]
    result=[]
    for y in fields:
        mean=float(np.einsum("ijk,i,j,k",y,w,w,w))
        v=y-mean
        var=float(np.einsum("ijk,i,j,k",v*v,w,w,w))
        first,total=[],[]
        for k in range(3):
            a=np.moveaxis(v,k,0)
            cond=np.einsum("ijk,j,k->i",a,w,w)
            within=a-np.einsum("ijk,i->jk",a,w)
            first.append(float((cond**2)@w/var))
            total.append(float(np.einsum("ijk,i,j,k",within**2,w,w,w)/var))
        result.append(dict(mean=mean,sd=math.sqrt(var),first_order=first,total=total))
    return result


def transform(v):
    # Independent log coordinates (R, tau, Rp/Rd) -> physical parameters.
    r,tau,u=np.exp(v)
    rp=r*u/(1+u)
    rd=r/(1+u)
    return np.array([rp,rd,tau*r/(rp*rd)])


def stats(signals):
    """Recreate only the recorded observation seed. Extract coefficients using an FFT."""
    rng=random.Random("healthhub-r2/2/"+str(signals))
    obs={}
    for sig in signals:
        t=np.arange(1,241)/240
        clean=90*gains(THETA,0.)[sig]+15*np.imag(gains(THETA,rate())[sig]*np.exp(rate()*t))
        noise=np.array([rng.gauss(0.,1.) for _ in range(241)])[:-1]
        m,h=coefficients(clean+NOISE[sig]*noise)
        obs[sig]=(m,h[0])
    return obs


def posterior(signals,n):
    """3D Gauss-Legendre integration in decorrelated coordinates with no mode search.

    This is a numerical check of seeded synthetic examples with a known generating
    parameter, not an estimator to be used when the true vector is unavailable.
    """
    obs=stats(signals)
    rp,rd,c=THETA
    r=rp+rd
    s=rp/r
    origin=np.log([r,c*rp*rd/r,rp/rd])
    slope=np.array([[1,0,1-s],[1,0,-s],[-1,1,2*s-1]])
    a=design(THETA,signals)@slope
    j=np.vstack([a,slope/SD[:,None]])
    # The integration window is set by the known synthetic centre and curvature.
    _,tri=np.linalg.qr(j,mode="reduced")
    x,w=np.polynomial.legendre.leggauss(n)
    mesh=np.stack(np.meshgrid(x,x,x,indexing="ij")).reshape(3,-1)
    v=origin[:,None]+np.linalg.solve(tri,10*mesh)
    theta=transform(v)
    logtheta=np.log(theta)
    ln=-.5*np.sum(((logtheta-np.log(MEDIAN)[:,None])/SD[:,None])**2,axis=0)
    for sig,(mean,harm) in obs.items():
        d0=mean-90*gains(theta,0.)[sig]
        d1=harm-15*gains(theta,rate())[sig]
        ln-=120*(d0*d0+.5*abs(d1)**2)/NOISE[sig]**2
    weights=np.einsum("i,j,k->ijk",w,w,w).ravel()*np.exp(ln-ln.max())
    weights/=weights.sum()
    interest=v if signals==("qout",) else logtheta
    m=interest@weights
    sd=np.sqrt((interest-m[:,None])**2@weights)
    return np.stack([m,sd],axis=1)


def independent_posterior(rows):
    comparisons=[]
    for j,sig in enumerate(PROFILE):
        estimates=[posterior(sig,n) for n in (48,72)]
        cloud=rows[3*j:3*j+3]
        ensure(all(tuple(r["signals"])==sig for r in cloud) and len(cloud)==3,"signal order")
        target=np.array([[r["mean"],r["sd"]] for r in cloud])
        def delta(other):
            a=estimates[-1]
            return dict(max_mean_change_in_sd=float((abs(a[:,0]-other[:,0])/a[:,1]).max()),
                        max_relative_sd_change=float(abs(a[:,1]/other[:,1]-1).max()))
        comparisons.append(dict(signals=sig,grid_48_to_72=delta(estimates[0]),
                                against_reference=delta(target),moments=estimates[-1].tolist()))
    return comparisons


def rerun(reference,replay):
    ensure(sha(reference)==PIN,"R2 reference changed, re-review needed")
    data=json.loads(reference.read_bytes())
    other=json.loads(replay.read_bytes())
    ensure(data["synthetic"] is True and data["verdict"]=="PASS" and
           [x["id"] for x in data["experiments"]]==["R2-"+str(i) for i in range(1,11)] and
           all(x["status"]=="PASS" for x in data["experiments"]),"incomplete study")
    diff=list(compare(data,other))
    ensure(max(diff)[0]<1e-5 and max(v for v,k in diff if "effective_draws" not in k)<1e-7,
           "replay disagrees")
    coverage=[v for v,k in diff if "/coverage/" in k]
    ensure(len(coverage)==90 and not any(coverage),"changed empirical coverage")
    for suffix in (".md",".svg"):
        ensure(reference.with_suffix(suffix).read_text(encoding="utf-8")==
               replay.with_suffix(suffix).read_text(encoding="utf-8"),"different results table or figure")
    ex={e["id"]:e for e in data["experiments"]}
    post=independent_posterior(ex["R2-2"]["rows"])
    ensure(max(value for row in post for key in ("grid_48_to_72","against_reference")
               for value in row[key].values())<1e-6, "posterior check")
    fisher=geometry_of_fisher()
    ensure([x["rank"] for x in fisher]==[3,3,3,2],"unexpected ranks")
    fmax=max(abs(u-v) for row,cloud in zip(fisher[:3],ex["R2-7"]["bounds"],strict=True)
             for u,v in zip(row["sd_log_x100"],cloud["cramer_rao_percent"],strict=True))
    ensure(fmax<1e-7,"Fisher bound")
    freq=frequencies()
    worst=max(abs(u-v) for row,cloud in zip(freq,ex["R2-9"]["rows"],strict=True)
              for u,v in zip(row["continuous_log_bias_x100"],cloud["bias_percent"],strict=True))
    ensure(worst<1e-8 and max(r["max_matched_abs_log_bias"] for r in freq)<1e-10,"inverse")
    coarse,fine=sobol(24),sobol(36)
    def gap(table):
        return max(abs(p-q) for a,b in zip(fine,table,strict=True) for k in ("first_order","total")
                   for p,q in zip(a[k],b[k],strict=True))
    delta=gap(ex["R2-10"]["rows"])
    ensure(max(delta,gap(coarse))<1e-7,"Sobol")
    # Conditional equality is a property of the forward map, independent of inference.
    rp,rd,c=THETA
    tau=c*rp*rd/(rp+rd)
    tests=[]
    for p in (1.2,2.,3.7,6.,9.):
        d=rp+rd-p
        alt=np.array([p,d,tau*(rp+rd)/(p*d)])
        tests.append(abs(gains(alt,rate())["qout"]-gains(THETA,rate())["qout"]))
    ensure(max(tests)<1e-12, "outflow equivalence")
    gauge=[]
    for factor in (.8,.98,1.02,1.15):
        alt=THETA*np.array([1/factor,1/factor,factor])
        for sig in ("qin","qout"):
            for z in (0.,rate(),rate(2)):
                gauge.append(abs(gains(alt,z)[sig]-factor*gains(THETA,z)[sig]))
    ensure(max(gauge)<1e-12,"flow-only pressure scale ambiguity")
    return dict(schema="healthhub.r2.local.v1",synthetic=True,clinical_use=False,
                reference_sha256=PIN,replay={"float_fields":len(diff),
                "different":sum(int(q>0) for q,_ in diff),"max_abs_difference":max(diff)[0],
                "max_field":max(diff)[1],"observed_coverage_cells_identical":len(coverage),
                "maximum_excluding_effective_draws":max(q for q,k in diff if "effective_draws" not in k)},
                quadrature=post,fisher=fisher,largest_information_bound_difference=fmax,
                production_stepper=freq,largest_log_bias_x100_difference=worst,
                outflow_family_max_error=float(max(tests)),pressure_scale_max_error=float(max(gauge)),
                sobol_order=["mean qin","amplitude qin","amplitude qout","mean Pc-Pv"],sobol_36=fine,
                sobol_max_delta_cloud=delta,sobol_max_delta_24=gap(coarse))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference",type=Path,default=ROOT/"reports/claude/results/r2.json")
    parser.add_argument("--replay",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    report=rerun(args.reference,args.replay)
    with args.out.open("x",encoding="utf-8",newline="\n") as f:
        json.dump(report,f,sort_keys=True,indent=2,allow_nan=False)
        f.write("\n")
    print("Synthetic R2 replay and independent calculations agree.")
