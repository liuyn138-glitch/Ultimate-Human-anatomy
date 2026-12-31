"""Different numerical path: direct sums, separable profile fit and componentwise checks.

The estimator uses a complex impedance and a multistart Jacobian. Here the
time constant of the *pressure-driven* ODE is the sole nonlinear parameter.
No calls to the production fitting, extraction or scoring functions below.
"""
import math

import numpy as np
from scipy.optimize import minimize_scalar

from hh.r5a import CFG, CHANNELS, CONFIG_HASH, require

F = CFG["fitting"]
K = len(CFG["harmonics"])


def sums(values, edges):
    """No FFT. Edges are supplied by the already validated timing paths."""
    data = np.empty((len(edges)-1, K+1), dtype=complex)
    waves = {}
    for row, (i, j) in enumerate(zip(edges[:-1], edges[1:], strict=True)):
        n = j-i
        if n not in waves:
            x = np.outer(np.arange(K+1), -2.*np.pi*np.arange(n)/n)
            w = (np.cos(x)+1j*np.sin(x))*(2./n)
            w[0] *= .5
            waves[n] = w
        data[row] = waves[n] @ values[i:j]
    return data


def profile(x, y, w, r):
    """R H = 1 + a s u/(1+s u), a=Rd/Rp, u=Rp*Rd*C/R."""
    a_min, a_max = np.exp(-np.asarray(F["share_logit"])[::-1])
    log_tau_min, log_tau_max = F["log_tau_s"]
    domain = log_tau_min-np.log1p(a_max), log_tau_max-np.log1p(a_min)
    base, target = x/r, y-x/r
    scale = float(np.vdot(y, y).real)
    energy = np.sum(abs(base)**2, axis=0)
    rhs = np.sum(base.conj()*target, axis=0)

    def parameters(log_u):
        u = math.exp(log_u)
        low = max(a_min, math.exp(log_tau_min)/u-1.)
        high = min(a_max, math.exp(log_tau_max)/u-1.)
        h = 1j*w*u/(1.+1j*w*u)
        raw = np.vdot(h, rhs).real/(energy @ (abs(h)**2))
        return float(min(max(raw, low), high)), h

    def loss(log_u):
        a, h = parameters(log_u)
        e = (a*h)*base - target
        return float(np.vdot(e, e).real/scale)

    grid = np.linspace(*domain, 1025)
    values = [loss(v) for v in grid]
    candidate = [(values[i], grid[i]) for i in (0, len(grid)-1)]
    for i in range(1, len(grid)-1):
        if values[i-1] >= values[i] <= values[i+1]:
            result = minimize_scalar(loss, method="bounded", bounds=(grid[i-1], grid[i+1]),
                                     options=dict(xatol=1.e-13))
            require(result.success and np.isfinite(result.fun), "profile search failed")
            candidate.append((result.fun, result.x))
    cost, z = min(candidate)
    a, h = parameters(z)
    rp = r/(1.+a)
    rd = r-rp
    return (1+a*h)/r, dict(Rp=rp, Rd=rd, C=math.exp(z)*r/(rp*rd),
                            training_sse=cost, sampled=1025, interior_minima=len(candidate)-2)


def norm2(a):
    return float(np.vdot(a, a).real)


def metrics(estimate, y, T):
    err = estimate-y
    diff = lambda a: a[1:]-a[:-1]
    # Orthogonal projection by mean energy, not the production centring routine.
    centered = lambda a: norm2(a)-norm2(a.sum(axis=0))/len(a)
    return dict(E=math.sqrt(norm2(err)/norm2(y)), S_T=1.-norm2(err)/norm2(y-T),
                S_c=1.-centered(err)/centered(y), S_delta=1.-norm2(diff(err))/norm2(diff(y)))


def verify_channel(p, q, part, summary):
    n = part.half
    r = float(p[:n, 0].real.sum()/q[:n, 0].real.sum())
    reported = summary["training"]
    require(abs(r-reported["R"]) < 1.e-10, "different DC fit")
    mask = []
    for j in range(1, K+1):
        x, y = p[:n, j], q[:n, j]
        pp, yy = norm2(x), norm2(y)
        keep = (pp >= CFG["mask"]["p_fraction_min"]*norm2(p[:n, 1:]) and
                yy >= CFG["mask"]["q_fraction_min"]*norm2(q[:n, 1:]) and
                abs(np.vdot(x, y))**2 >= CFG["mask"]["coherence_min"]*pp*yy)
        if keep:
            mask.append(j)
    require(mask == [row["k"] for row in reported["harmonics"] if row["keep"]], "different harmonics")
    P, Y = p[:, mask], q[:, mask]
    T = Y[:n].mean(axis=0)
    w = np.array(mask)*(2.*math.pi/part.period)
    profile_H, identified = profile(P[:n], Y[:n], w, r)
    primary = reported["models"]["RCR"]
    profile_difference = abs(identified["training_sse"]-primary["train_sse"])
    profile_score = metrics(profile_H*P[n:], Y[n:], T)
    require(profile_difference < 1.e-10 and
            abs(profile_score["E"]-summary["scores"]["RCR"]["values"]["E"]) < 1.e-6,
            "independent profile fit differs")
    transfers = {"R": np.full(len(mask), 1./r),
                 "free": np.array([np.linalg.lstsq(P[:n, j, None], Y[:n, j], rcond=None)[0][0]
                                   for j in range(len(mask))])}
    for name in ("RCR", "delay", "split", "inertia"):
        v = reported["models"][name]["parameters"]
        # State equations in Q and Pc: (Rp+sL) Q + Pc = P, -Q + (sC + 1/Rd) Pc = 0.
        out = []
        for s in 1j*w:
            system = [[v["Rp"]+s*v["L"], 1.], [-1., 1./v["Rd"]+s*v["C"]]]
            out.append(np.linalg.solve(system, [1., 0.])[0]*np.exp(-s*v["delay_ms"]*.001))
        transfers[name] = np.array(out)
    all_scores = {name: metrics(P[n:]*h, Y[n:], T) for name, h in transfers.items()}
    all_scores["template"] = metrics(T, Y[n:], T)
    delta = max(abs(m-summary["scores"][name]["values"][key])
                for name, ms in all_scores.items() for key, m in ms.items())
    require(delta < 1.e-10, "independent metric error")
    return dict(R=r, selected=mask, metrics=all_scores, max_abs_metric_difference=delta,
                independent_profile=identified, profile_test=profile_score,
                loss_difference=profile_difference)


def run(directory, primary):
    from .source import read_development
    from hh.r5a.beats import Partition, pressure_edges
    p, q, supplied, _ = read_development(directory)
    answer = {}
    for name, part in (("archive", supplied), ("pressure", Partition.checked(pressure_edges(p), len(p)))):
        x = sums(p, part.edges)
        src = primary["splits"][name]
        channels = {ch: verify_channel(x, sums(q[ch], part.edges), part, src["channels"][ch])
                    for ch in CHANNELS}
        means = {m: sum(ch["metrics"][m]["E"] for ch in channels.values())/2.
                 for m in CFG["models"]}
        D = means["RCR"]-min(1.6*means["free"], .5*means["R"])
        require(abs(D-src["equal"]["direction"]["D"]) < 1.e-10, "independent D")
        answer[name] = dict(D=D, channels=channels)
    return dict(schema="healthhub.r5a.direct.v1", subject="716", source_kind="development",
                config_sha256=CONFIG_HASH, splits=answer, independent_author=False)
