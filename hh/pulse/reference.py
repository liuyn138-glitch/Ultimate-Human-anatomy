"""Independent exact characteristic and Laplace-domain checks, without time marching."""
import cmath
import math


def z_load(s, rp, rd=0., cap=0.):
    return rp+rd/(1+s*rd*cap)


def impedance(tube, load, s):
    if load.kind == "absorb":
        return tube.zc
    return z_load(s, load.rp, load.rd, load.cap)


def reflection(z, zc):
    return (z-zc)/(z+zc)


def transfer(tube, s, distance):
    """[p, q](x) = [[a,b],[c,a]] [p,q](x+d). No roots in denominators at DC."""
    if not 0 <= distance <= tube.length:
        raise ValueError("reference position outside tube")
    series = tube.density/tube.ad*(s+tube.drag/tube.ad)
    shunt = tube.ad/(tube.density*tube.cd**2)*s
    y = cmath.sqrt(series*shunt)*distance
    t = distance*(cmath.sinh(y)/y if y else 1)
    return cmath.cosh(y), t*series, t*shunt


def phasor(tube, load, s, x, *, given="q"):
    """Perturbation p and q per unit inlet flow or pressure about rest, exp(+iwt)."""
    a, b, c = transfer(tube, s, tube.length)
    z = impedance(tube, load, s)
    if given not in ("p", "q"):
        raise ValueError("specify p or q")
    den = a*z+b if given == "p" else c*z+a
    h, j, k = transfer(tube, s, tube.length-x)
    return (h*z+j)/den, (k*z+h)/den


def inviscid(tube, flow, t, x):
    q = flow(t-x/tube.cd)
    return tube.zc*q, q


def simple_wave(tube, flow, t, x):
    """Nonlinear smooth, pre-shock, inviscid, right-running solution by retarded time."""
    if tube.viscosity or x < 0 or x > tube.length:
        raise ValueError("simple-wave domain")
    cd = tube.cd
    c = cd
    for _ in range(60):
        lag = x/(5*c-4*cd)
        q = flow(t-lag)
        nxt = cd+q/(4*tube.ad*(c/cd)**4)
        if abs(nxt-c) < 2e-15*cd:
            return tube.pref+2*tube.density*(nxt**2-cd**2), q
        c = nxt
    raise ArithmeticError("non-contracting retarded-time map")


def viscous_envelope(tube, distance):
    return math.exp(-tube.drag*distance/(2*tube.cd*tube.ad))
