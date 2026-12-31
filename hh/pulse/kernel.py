"""SI finite-volume kernel. Numba is optional for small checks, no relaxed floating point."""
import math
import numpy as np

try:
    from numba import njit
except ImportError:
    def njit(**_):
        return lambda f: f


@njit(cache=True)
def state(a, q, ad, cd, limit):
    if not (math.isfinite(a) and a > 0. and math.isfinite(q)):
        raise ValueError("non-positive area or non-finite state")
    u = q/a
    c = cd*math.sqrt(math.sqrt(a/ad))
    if not abs(u) < limit*c:
        raise ValueError("outside subcritical envelope")
    return u, c


@njit(cache=True)
def ends(y, drive, pc, constants, flags, diagnostic):
    """One outgoing invariant from a quadratic fit to three adjacent cell averages."""
    ad, cd, rho, pref, _, rp, rd, _, pv, tolerance, limit, _, _ = constants
    inlet, outlet, iterations = flags
    n = y.shape[1]
    # A rounded reconstruction of c from A is independently checked below.
    # Stop the internal iteration strictly inside its external acceptance budget.
    target_tol = tolerance/8
    a = y[0, 0]+(5*(y[0, 0]-y[0, 1])+2*(y[0, 2]-y[0, 1]))/6
    q = y[1, 0]+(5*(y[1, 0]-y[1, 1])+2*(y[1, 2]-y[1, 1]))/6
    u, c = state(a, q, ad, cd, limit)
    back = u-4*(c-cd)
    if inlet == 1:  # pressure
        radius = 1+(drive-pref)/(2*rho*cd**2)
        if not radius > 0:
            raise ValueError("invalid inlet pressure")
        ratio = math.sqrt(radius)
        al = ad*radius**2
        ql = al*(back+4*cd*(ratio-1))
    else:
        ratio = c/cd
        for it in range(iterations):
            if not ratio > 0.:
                raise ValueError("invalid inlet radius")
            al = ad*ratio**4
            u = back+4*cd*(ratio-1)
            residual = al*u-drive
            if abs(residual) <= target_tol*min(ad, al)*cd:
                break
            if ratio <= 0. or u+cd*ratio <= 0.:
                raise ValueError("invalid inlet root")
            ratio -= residual/(4*ad*ratio**3*(u+cd*ratio))
        else:
            raise ValueError("inlet solve did not converge")
        diagnostic[0] = max(diagnostic[0], it+1)
        ql = drive
    ul, cl = state(al, ql, ad, cd, limit)
    mismatch = abs(ul-4*(cl-cd)-back)/cd
    if inlet == 1:
        mismatch = max(mismatch, abs(pref+2*rho*(cl*cl-cd*cd)-drive)/(rho*cd**2))

    a = y[0, n-1]+(5*(y[0, n-1]-y[0, n-2])+2*(y[0, n-3]-y[0, n-2]))/6
    q = y[1, n-1]+(5*(y[1, n-1]-y[1, n-2])+2*(y[1, n-3]-y[1, n-2]))/6
    u, c = state(a, q, ad, cd, limit)
    forward = u+4*(c-cd)
    if outlet == 0:  # zero incoming characteristic perturbation
        ratio = 1+forward/(8*cd)
        ar = ad*ratio**4
        qr = ar*forward/2
    else:
        ratio = c/cd
        offset = pc if outlet == 2 else pv
        for it in range(iterations):
            if not ratio > 0.:
                raise ValueError("invalid outlet radius")
            ar = ad*ratio**4
            u = forward-4*cd*(ratio-1)
            qr = ar*u
            residual = pref-offset+2*rho*cd**2*(ratio**2-1)-rp*qr
            if abs(residual) <= target_tol*rho*cd**2:
                break
            if ratio <= 0. or u-cd*ratio >= 0.:
                raise ValueError("invalid outlet root")
            ratio -= residual/(4*rho*cd**2*ratio-4*rp*ad*ratio**3*(u-cd*ratio))
        else:
            raise ValueError("outlet solve did not converge")
        diagnostic[0] = max(diagnostic[0], it+1)
    ur, cr = state(ar, qr, ad, cd, limit)
    mismatch = max(mismatch, abs(ur+4*(cr-cd)-forward)/cd)
    if outlet == 0:
        mismatch = max(mismatch, abs(ur-4*(cr-cd))/cd)
    else:
        target = pc if outlet == 2 else pv
        mismatch = max(mismatch, abs(pref+2*rho*(cr**2-cd**2)-target-rp*qr)/(rho*cd**2))
    if not math.isfinite(pc) or not mismatch <= tolerance:
        raise ValueError("characteristic or load mismatch")
    qd = (pc-pv)/rd if outlet == 2 else qr
    diagnostic[1] = max(diagnostic[1], mismatch)
    return al, ql, ar, qr, qd, max(abs(ul)+cl, abs(ur)+cr)


@njit(cache=True, inline="always")
def reconstruct(y, i, left, right):
    """Third-order face traces from averages. Use boundary point constraints at the ends."""
    a, b = y[i-1], y[i]
    if i == 1:
        minus = a + .5*(a-left) + .25*(b-a)
    else:
        minus = a + ((a-y[i-2])+2*(b-a))/6
    if i == len(y)-1:
        plus = b + .5*(b-right) + .25*(a-b)
    else:
        plus = b + ((b-y[i+1])+2*(a-b))/6
    return minus, plus


@njit(cache=True)
def rhs(y, step, drive, pc, constants, flags, diagnostic):
    ad, cd, _, _, drag, _, _, _, _, _, limit, dx, dt = constants
    al, ql, ar, qr, qd, speed = ends(y, drive, pc, constants, flags, diagnostic)
    a, q = y[0], y[1]
    n = len(a)
    potential = (2/3)*cd**2/math.sqrt(ad)
    mass, moment = ql, ql**2/al+potential*al*math.sqrt(al)
    low = min(al, ar)
    mach = 0.
    for i in range(1, n+1):
        if i < n:
            am, ap = reconstruct(a, i, al, ar)
            qm, qp = reconstruct(q, i, ql, qr)
            um, cm = state(am, qm, ad, cd, limit)
            up, cp = state(ap, qp, ad, cd, limit)
            signal = max(abs(um)+cm, abs(up)+cp)
            mass_next = .5*(qm+qp-signal*(ap-am))
            moment_next = .5*((qm*um+potential*am*math.sqrt(am))+
                              (qp*up+potential*ap*math.sqrt(ap))-signal*(qp-qm))
            speed = max(speed, signal)
        else:
            mass_next, moment_next = qr, qr**2/ar+potential*ar*math.sqrt(ar)
        u, c = state(a[i-1], q[i-1], ad, cd, limit)
        speed = max(speed, abs(u)+c)
        mach = max(mach, abs(u)/c)
        low = min(low, a[i-1])
        step[0, i-1] = (mass-mass_next)/dx
        step[1, i-1] = (moment-moment_next)/dx-drag*u
        mass, moment = mass_next, moment_next
    courant = speed*dt/dx
    relaxation = drag*dt/low
    diagnostic[2] = max(diagnostic[2], courant)
    diagnostic[3] = max(diagnostic[3], relaxation)
    diagnostic[4] = min(diagnostic[4], low)
    diagnostic[5] = max(diagnostic[5], mach)
    if not courant <= diagnostic[6] or not relaxation <= diagnostic[7]:
        raise ValueError("CFL or drag step exceeded")
    return al, ql, ar, qr, qd


@njit(cache=True)
def observe(trace, i, y, pc, dx, al, ql, ar, qr, qd):
    m = y.shape[1]//2
    trace[i, 0], trace[i, 1] = al, ql
    for j in range(2):
        f = y[j]
        trace[i, 2+j] = .5*(f[m-1]+f[m])+((f[m-1]-f[m-2])+(f[m]-f[m+1]))/12
    trace[i, 4], trace[i, 5], trace[i, 6] = ar, qr, pc
    # Independent volume from cell averages. Pairwise cancellation is important
    # when the net inflow is tiny relative to the static tube volume.
    total = correction = 0.
    for x in y[0]:
        part = x-correction
        new = total+part
        correction = (new-total)-part
        total = new
    trace[i, 7], trace[i, 8] = total*dx, qd


@njit(cache=True)
def integrate(y, pc, forcing, constants, flags, diagnostic, trace, receipts, frames, indices):
    """In place. One cycle/window, RK4 flux quadrature, native samples at both ends."""
    ad, cd, _, _, _, _, _, cap, _, _, limit, dx, dt = constants
    n = y.shape[1]
    a, b, c = np.empty_like(y), np.empty_like(y), np.empty_like(y)
    count = len(receipts)
    snap = 0
    for i in range(count):
        diagnostic[8] = i
        if snap < len(indices) and indices[snap] == i:
            frames[snap] = y
            snap += 1
        a[:] = y
        p = pc
        fi = fr = fd = fabs = 0.
        for stage in range(4):
            amp = dt/6 if stage == 0 or stage == 3 else dt/3
            step_size = dt/2 if stage < 2 else dt
            index = 2*i + (0 if stage == 0 else (2 if stage == 3 else 1))
            al, ql, ar, qr, qd = rhs(a, b, forcing[index], p, constants, flags, diagnostic)
            if stage == 0:
                observe(trace, i, y, pc, dx, al, ql, ar, qr, qd)
            fi += amp*ql
            fr += amp*qr
            fd += amp*qd
            fabs += amp*abs(ql)
            if stage != 3 and flags[1] == 2:
                p = pc+step_size*(qr-qd)/cap
            for j in range(2):
                for k in range(n):
                    if stage == 0:
                        c[j, k] = amp*b[j, k]
                    else:
                        c[j, k] += amp*b[j, k]
                    if stage != 3:
                        a[j, k] = y[j, k]+step_size*b[j, k]
                    else:
                        y[j, k] += c[j, k]
        receipts[i, 0], receipts[i, 1] = fi, fr
        receipts[i, 2], receipts[i, 3] = fd, fabs
        if flags[1] == 2:
            pc += (fr-fd)/cap
    diagnostic[8] = count
    for i in range(n):
        state(y[0, i], y[1, i], ad, cd, limit)
    if snap < len(indices) and indices[snap] == count:
        frames[snap] = y
    al, ql, ar, qr, qd, _ = ends(y, forcing[-1], pc, constants, flags, diagnostic)
    observe(trace, count, y, pc, dx, al, ql, ar, qr, qd)
    return pc
