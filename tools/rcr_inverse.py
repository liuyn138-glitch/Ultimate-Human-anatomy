"""Independent, synthetic-only RCR checks in impedance coordinates. No validation imports."""
from __future__ import annotations
import math
import numpy as np


def ensure(ok, message):
    if not ok:
        raise ValueError(message)


def rate(harmonic=1, steps=None, period=1.):
    ensure(type(harmonic) is int and harmonic>0 and math.isfinite(period) and period>0, "frequency")
    w=2*math.pi*harmonic/period
    if steps is None:
        return 1j*w
    ensure(type(steps) is int and steps>2*harmonic, "undersampled harmonic")
    dt=period/steps
    # Stable real part also for small angles.
    return complex(2*math.sin(.5*w*dt)**2,math.sin(w*dt))/dt


def impedance(theta, z):
    """Input impedance of series Rp plus parallel Rd,C. theta contains physical values."""
    rp,rd,c=np.asarray(theta,dtype=float)
    return rp+rd/(1+z*rd*c)


def gains(theta, z):
    rp,rd,c=np.asarray(theta,dtype=float)
    qi=1/impedance(theta,z)
    qo=qi/(1+z*rd*c)
    return dict(qin=qi,qout=qo,pc=rd*qo)


def coefficients(values, harmonics=(1,)):
    """DC and positive harmonics for samples at t=k*T/N, k=1..N. Sine convention."""
    a=np.asarray(values,float)
    ensure(a.ndim==1 and len(a)>=4 and np.isfinite(a).all(), "sample vector")
    f=np.fft.rfft(np.roll(a,1))/len(a)
    ensure(all(type(k) is int and 0<2*k<len(a) for k in harmonics), "aliased frequency")
    return f[0].real, np.array([2j*f[k] for k in harmonics])


def inverse(total, zinput, z):
    """From DC resistance and one complex harmonic. No prior or minimizer.

    1/(R - Zin) = 1/Rd + 1/(Rd^2 C) * (1/z). Two real coefficients
    are uniquely determined if this reciprocal has an imaginary component.
    """
    ensure(np.isfinite(z) and z.imag!=0, "a nonzero frequency is required")
    ensure(np.isfinite(total).all() and np.all(np.asarray(total)>0) and np.isfinite(zinput).all(),
           "nonfinite or negative DC input")
    gap=total-zinput
    ensure(np.all(abs(gap)>np.abs(total)*1e-13),"unresolved storage")
    y=1/gap
    slope=y.imag/(1/z).imag
    intercept=y.real-slope*(1/z).real
    ensure(np.all(intercept>0) and np.all(slope>0), "nonphysical impedance")
    rd=1/intercept
    result=np.asarray([total-rd,rd,intercept*intercept/slope])
    ensure(np.all(result>0) and np.isfinite(result).all(),"inadmissible RCR fit")
    return result


def derivatives(theta, z):
    """Log-parameter derivatives using series/parallel impedances."""
    rp,rd,c=theta
    v=1+z*rd*c
    qi=1/impedance(theta,z)
    dqi=-qi**2*np.array([rp,rd/v**2,-rd*(v-1)/v**2])
    dqo=dqi/v-qi*(v-1)/v**2*np.array([0,1,1])
    dpc=dqo*rd+rd*qi/v*np.array([0,1,0])
    return dict(qin=dqi,qout=dqo,pc=dpc)


def design(theta, signals, *, steps=240, mean=90., harmonics=((1,15.),), noise=None,
           delayed=0., fit_delay=False):
    """Whitened time-domain Jacobian. Delay parameter, if included, is in seconds."""
    ensure(type(steps) is int and steps>=4 and len(signals)>0, "invalid observation")
    if noise is None:
        noise={"qin":.1,"qout":.1,"pc":1.}
    time=np.arange(1,steps+1)/steps
    allrows=[]
    for sig in signals:
        ensure(sig in ("qin","qout","pc") and math.isfinite(noise[sig]) and noise[sig]>0,"signal or noise")
        jac=np.tile(mean*derivatives(theta,0.)[sig],(steps,1))
        lag=np.zeros(steps)
        for k,amp in harmonics:
            ensure(2*k<steps,"undersampled")
            s=rate(k)
            basis=amp*np.exp(s*(time-delayed))
            jac+=np.imag(basis[:,None]*derivatives(theta,s)[sig])
            lag+=np.imag(-s*basis*gains(theta,s)[sig])
        if fit_delay:
            jac=np.column_stack([jac,lag])
        allrows.append(jac/noise[sig])
    return np.vstack(allrows)


def bound(jac):
    ensure(np.isfinite(jac).all() and len(jac)>=jac.shape[1], "invalid design")
    _,s,vt=np.linalg.svd(jac,full_matrices=False)
    ensure(s[-1]>s[0]*1e-10, "design is rank deficient")
    return np.sqrt(np.sum((vt/s[:,None])**2,axis=0))
