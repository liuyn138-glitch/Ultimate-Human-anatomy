"""Clock offsets in a synthetic prescribed-pressure RCR. Does a second known harmonic help?"""
import argparse
import json
from pathlib import Path
import sys
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.rcr_inverse import bound, design, ensure, impedance, inverse, rate

THETA=np.array([4.,8.,.12])
FREQ=((1,15.),(2,4.))
SIGMA=.1
N=240
SEED=30112026


def predictions(parameters, include_delay):
    """Compressed DC and (sin,cos) pairs for a population of parameter values."""
    v=np.asarray(parameters,float)
    ensure(v.ndim==2 and v.shape[1]==3+int(include_delay) and np.isfinite(v).all(),"dimensions")
    theta=np.exp(v[:,:3]).T
    rp,rd,c=theta
    lag=v[:,3] if include_delay else 0.
    dc=90/(rp+rd)
    signal=[dc]
    jac=[-90*np.stack([rp,rd,rp*0,rp*0],axis=1)/(rp+rd)[:,None]**2]
    for k,amplitude in FREQ:
        z=rate(k)
        a=1+z*rd*c
        Z=impedance(theta,z)
        flow=amplitude*np.exp(-z*lag)/Z
        signal.extend((flow.real,flow.imag))
        q=rd/a**2
        grad=-flow[:,None]*np.stack([rp/Z,q/Z,-(a-1)*q/Z,z*np.ones(len(v))],axis=1)
        jac.extend((grad.real,grad.imag))
    return np.stack(signal,axis=1),np.stack(jac,axis=1)[:,:,:v.shape[1]]


def fit(measured,include_delay):
    """Batched Gauss-Newton, QR step, local fit. Input consists only of flow coefficients."""
    x=np.asarray(measured,float)
    ensure(x.ndim==2 and x.shape[1]==5 and np.isfinite(x).all() and np.all(x[:,0]>0),"data")
    h=x[:,1]+1j*x[:,2]
    ensure(np.all(abs(h)>1e-10),"weak fundamental")
    guess=inverse(90/x[:,0],15/h,rate())
    params=np.log(guess.T)
    if include_delay:
        params=np.column_stack([params,np.zeros(len(params))])
    noise=(SIGMA/np.sqrt(N))*np.sqrt([1.,2.,2.,2.,2.])
    for i in range(24):
        y,jac=predictions(params,include_delay)
        q,r=np.linalg.qr(jac/noise[None,:,None],mode="reduced")
        right=q.transpose(0,2,1)@((x-y)/noise)[:,:,None]
        move=np.linalg.solve(r,right)[:,:,0]
        params+=move
        ensure(np.isfinite(params).all() and np.max(abs(params[:,:3]))<10,"divergent iterate")
        if np.max(abs(move))<1e-11:
            break
    else:
        raise ValueError("nonconvergence")
    y,_=predictions(params,include_delay)
    return params,np.sum(((x-y)/noise)**2,axis=1),i+1


def study():
    z=rate()
    delays=[]
    for ms in (-10,-5,-2,-1,0,1,2,5,10):
        delta=ms/1000
        Z=impedance(THETA,z)*np.exp(z*delta)
        ambiguous=inverse(12.,Z,z)
        target=np.r_[np.log(THETA),delta]
        measured,_=predictions(target[None],True)
        solution,error,_=fit(measured,True)
        fixed,misfit,_=fit(measured,False)
        delays.append(dict(true_delay_ms=ms,single_tone_zero_delay_bias_percent=(100*(ambiguous/THETA-1)).tolist(),
                           single_tone_impedance_residual=float(abs(impedance(ambiguous,z)-Z)),
                           two_tone_zero_delay_misfit=float(misfit[0]),
                           two_tone_free_delay_max_error=float(abs(solution[0]-target).max()),
                           two_tone_free_delay_misfit=float(error[0])))
    ensure(max(d["single_tone_impedance_residual"] for d in delays)<1e-12 and
           max(d["two_tone_free_delay_max_error"] for d in delays)<1e-10,"noise-free recovery")
    ranks=[]
    for amp in (0.,.25,1.,2.,4.,8.):
        wave=((1,15.),(2,amp))
        jac=design(THETA,("qin",),harmonics=wave,fit_delay=True,delayed=.005)
        r=int(np.linalg.matrix_rank(jac))
        ranks.append(dict(second_amplitude_mmHg=amp,rank=r,
                          log_parameter_sd_x100=(100*bound(jac)[:3]).tolist() if r==4 else None,
                          delay_sd_ms=float(1000*bound(jac)[3]) if r==4 else None))
    ensure([r["rank"] for r in ranks]==[3,4,4,4,4,4],"rank")
    # Orthogonal projection over one full cycle makes these five Gaussian
    # coefficients independent. This is equivalent to 240 iid noisy time samples.
    truth=np.r_[np.log(THETA),.005]
    clean,_=predictions(truth[None],True)
    rng=np.random.default_rng(SEED)
    observations=clean+np.sqrt([1.,2.,2.,2.,2.])*SIGMA/np.sqrt(N)*rng.normal(size=(4096,5))
    estimate,residual,iterations=fit(observations,True)
    fixed,wrong,_=fit(observations,False)
    errors=estimate-truth
    sd=bound(design(THETA,("qin",),harmonics=FREQ,fit_delay=True,delayed=.005))
    ratio=errors.std(0,ddof=1)/sd
    coverage=np.mean(abs(errors/sd)<=1.959963984540054,axis=0)
    ensure(np.max(abs(ratio-1))<.1 and np.max(abs(coverage-.95))<.02,"repeat study")
    result=dict(samples=len(estimate),iterations=iterations,truth_delay_ms=5,frequency_pair_Hz=[1,2],
                log_parameter_sd_x100=(100*errors[:,:3].std(0,ddof=1)).tolist(),
                delay_error_mean_ms=float(1000*errors[:,3].mean()),
                delay_sd_ms=float(1000*errors[:,3].std(ddof=1)),sd_over_local_bound=ratio.tolist(),
                fixed_width_coverage=coverage.tolist(),median_misfit=float(np.median(residual)),
                fixed_zero_delay_median_misfit=float(np.median(wrong)),
                fixed_zero_delay_median_bias_percent=(100*(np.exp(np.median(fixed,axis=0))/THETA-1)).tolist())
    return dict(schema="healthhub.delay.v1",synthetic=True,clinical_use=False,seed=SEED,
                parameters=["ln Rp","ln Rd","ln C","delay_s"],theta=THETA.tolist(),dt_s=1/N,
                assumed_flow_sd_ml_s=SIGMA,drive="90 + 15 sin(2πt) [+ 4 sin(4πt)] mmHg",
                scope="Known pressure and amplitudes, continuous impedances, one synthetic cycle. Local fits only.",
                noise_free=delays,local_information=ranks,repetitions=result)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",required=True,type=Path)
    dest=p.parse_args().out
    report=study()
    with dest.open("x",encoding="utf-8",newline="\n") as f:
        json.dump(report,f,indent=2,ensure_ascii=False,sort_keys=True,allow_nan=False)
        f.write("\n")
    print(report["repetitions"])
