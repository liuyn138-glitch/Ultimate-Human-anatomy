"""Independent frequency-domain fits. Fit and predict have disjoint interfaces."""
from dataclasses import dataclass
from hashlib import sha256

import numpy as np
from scipy.optimize import least_squares
from scipy.special import expit

from . import CFG, MODELS, Unavailable, encode, fingerprint, require
from .beats import ACQ, N

F = CFG["fitting"]
M = CFG["mask"]
ORDER = ("share_logit", "log_tau_s", "delay_10ms", "log_dynamic_ratio", "log_L")
DIMS = {"RCR": 2, "delay": 3, "split": 4, "inertia": 5}


def validate_matrix(a, name):
    x = np.asarray(a)
    require(x.dtype.kind in "fiuc" and x.ndim == 2 and x.shape[1] == N+1 and x.shape[0] > 0,
            "expected one DC and ten harmonic columns for " + name)
    require(np.isfinite(x).all() and np.max(np.abs(x)) < 1.e8 and not x[:, 0].imag.any(),
            "invalid values or DC in " + name)
    return x.astype(np.complex128, copy=False)


def valid_means(p, q):
    for vec, field in ((p, "pressure_mmHg"), (q, "flow_ml_s")):
        lo, hi = ACQ["training_mean_"+field]
        require(lo <= vec[:, 0].real.mean() <= hi, "check units of training mean "+field)


def selection(P, Y, period):
    """Uncentred magnitude-squared coherence of the complex beat pairs."""
    m = M["p_fraction_min"], M["q_fraction_min"]
    pp, yy = [np.sum(np.abs(a)**2, axis=0) for a in (P, Y)]
    cross = np.sum(P.conj()*Y, axis=0)
    for power, name in zip((pp, yy), ("pressure", "flow"), strict=True):
        require(np.sqrt(power.sum()/P.size) >= M["min_ac_rms_native"], "no AC power in " + name)
    good = pp > 0.
    free = np.full(N, np.nan+0j)
    np.divide(cross, pp, out=free, where=good)
    mask = np.zeros(N, dtype=bool)
    details = []
    for j, (px, py) in enumerate(zip(pp, yy, strict=True)):
        coh = float(abs(cross[j])**2/(px*py)) if px*py > 0 else None
        pf, qf = float(px/pp.sum()), float(py/yy.sum())
        reasons = []
        if pf < m[0]:
            reasons.append("pressure power")
        if qf < m[1]:
            reasons.append("flow power")
        if coh is None or coh < M["coherence_min"]:
            reasons.append("undefined coherence" if coh is None else "low coherence")
        mask[j] = not reasons
        details.append(dict(k=j+1, frequency_hz=(j+1)/period, keep=not reasons,
                            p_fraction=pf, q_fraction=qf, coherence=coh, reasons=reasons))
    return mask, free, pp, yy, details


def response(x, w, R):
    """Positive components, exact static tie for the first two nested models.

    x=(logit(s), ln(Rd C), delta / .01 s, ln(Rdyn/R), ln L) truncated by model.
    Returns complex admittance and analytic derivatives in those coordinates.
    """
    size = len(x)
    s, tau = expit(x[0]), np.exp(x[1])
    delay = x[2]*.01 if size >= 3 else 0.
    r = R*np.exp(x[3]) if size >= 4 else R
    L = np.exp(x[4]) if size == 5 else 0.
    iw = 1j*w
    h = 1./(1.+iw*tau)
    base = r*(s + (1.-s)*h)
    z = base + iw*L
    H = np.exp(-iw*delay)/z
    term = -H*r*(1.-s)*(1.-h)/z
    derivs = [term*s, -term*h, -.01*iw*H, -H*base/z, -H*iw*L/z]
    return H, np.column_stack(derivs[:size])


def components(x, R):
    r = float(R*np.exp(x[3]) if len(x) >= 4 else R)
    rp = float(expit(x[0])*r)
    rd = r-rp
    require(rp > 0 and rd > 0, "nonpositive component")
    return dict(Rp=rp, Rd=rd, C=float(np.exp(x[1])/rd), dynamic_ratio=r/R,
                delay_ms=float(10*x[2]) if len(x) >= 3 else 0.,
                L=float(np.exp(x[4])) if len(x) == 5 else 0.)


def starts(size):
    # Same prefixes for nested models. Include both short and long relaxation.
    rng = np.random.default_rng(F["seed"])
    anchors = [[-1., -2.6, 0., 0., -3.], [-3., -4., .6, -.7, -1.8],
               [0., -1., -.6, -.25, -5.], [-6., -3.2, 1.5, -.6, -2.]]
    grid = rng.uniform([-5., -5., -2., -1., -6.], [1.5, .3, 2., .6, -.5],
                       size=(F["starts"]-len(anchors), 5))
    return np.vstack((anchors, grid))[:, :size]


def bounds(size):
    box = np.array([F["share_logit"], F["log_tau_s"], np.asarray(F["delay_ms"])/10.,
                    F["log_dynamic_ratio"], F["log_L"]], dtype=float)
    return box[:size].T


def real_stack(array):
    return np.concatenate([array.real, array.imag], axis=0)


def optimize(name, R, w, weight, free, *, optimizer=least_squares):
    """Return a selected response only after checking every start separately."""
    size = DIMS[name]
    lo, hi = bounds(size)
    eps = F["tolerance"]

    def residual(x):
        return real_stack((response(x, w, R)[0]-free)*weight)

    def jac(x):
        return real_stack(response(x, w, R)[1]*weight[:, None])

    candidates, records = [], []
    for idx, x0 in enumerate(starts(size)):
        row = dict(index=idx, start=x0.tolist(), accepted=False, cost=None, x=None)
        try:
            opt = optimizer(residual, x0, jac=jac, bounds=(lo, hi), max_nfev=F["max_nfev"],
                            ftol=eps, xtol=eps, gtol=eps)
            row.update(code=int(opt.status), nfev=int(opt.nfev))
            if np.isfinite(opt.cost):
                row["cost"] = float(opt.cost)
            require(np.all(np.isfinite(opt.x)), "non-finite parameters")
            row["x"] = opt.x.tolist()
            require(opt.success and opt.status in (1, 2, 3, 4), "solver did not converge")
            require(np.all((opt.x >= lo) & (opt.x <= hi)), "out of bounds")
            require(np.isfinite(opt.cost) and np.isfinite(opt.optimality) and np.isfinite(opt.fun).all()
                    and np.isfinite(opt.jac).all(), "non-finite solver result")
            r = residual(opt.x)
            cost = float(.5*(r@r))
            require(np.isfinite(cost) and np.isclose(cost, opt.cost, rtol=1.e-10, atol=1.e-16),
                    "objective mismatch")
            row.update(accepted=True, optimality=float(opt.optimality),
                       active=np.flatnonzero((opt.x-lo < 1.e-5) | (hi-opt.x < 1.e-5)).tolist())
            candidates.append((cost, idx, opt.x.copy()))
        except (ValueError, ArithmeticError, np.linalg.LinAlgError, RuntimeError) as exc:
            row["reason"] = str(exc) if isinstance(exc, Unavailable) else type(exc).__name__
        records.append(row)
    if not candidates:
        return None, dict(status="FAILED", reason="no successful finite start", starts=records)
    cost, index, x = min(candidates, key=lambda t: (t[0], t[1]))
    singular = np.linalg.svd(jac(x), compute_uv=False)
    rank = int(np.sum(singular > F["svd_rtol"]*singular[0]))
    return x, dict(status="OK", chosen=index, starts=records, parameters=components(x, R),
                   structure_sse=2*cost, penalty_sse=0., dimension=size, rank=rank,
                   singular_values=singular.tolist(), coordinates=list(ORDER[:size]))


@dataclass(frozen=True)
class Trained:
    period: float
    R: float
    mask: np.ndarray
    template: np.ndarray
    transfers: dict
    report: dict

    def digest(self):
        return sha256(encode(self.report)+fingerprint(self.template, self.mask,
                      *(self.transfers[k] for k in sorted(self.transfers))).encode()).hexdigest()

    def predict(self, pressure):
        p = validate_matrix(pressure, "prediction pressure")
        out = {"template": np.broadcast_to(self.template, p.shape).copy()}
        for name, h in self.transfers.items():
            out[name] = np.column_stack((p[:, 0]/self.R, p[:, 1:]*h))
        for name, arr in out.items():
            require(np.isfinite(arr[:, 1:][:, self.mask]).all(), "invalid selected prediction "+name)
            arr.flags.writeable = False
        return out


def fit(pressure_train, flow_train, period, *, models=MODELS, optimizer=least_squares):
    """DC + ten harmonics in each row. No held-out flows or full-record timing."""
    p, y = validate_matrix(pressure_train, "pressure"), validate_matrix(flow_train, "flow")
    require(p.shape == y.shape and len(p) >= ACQ["min_beats"]//2, "insufficient aligned training data")
    valid_means(p, y)
    require(.15 <= period <= .6 and set(models) <= set(MODELS), "period must be in s or unknown model")
    R = float(p[:, 0].real.mean()/y[:, 0].real.mean())
    P, Y = p[:, 1:], y[:, 1:]
    mask, free, pp, yy, details = selection(P, Y, period)
    if not mask.any():
        error = Unavailable("no retained harmonics")
        error.harmonics = details
        raise error
    w = 2*np.pi/period*np.arange(1, N+1)
    weight = np.sqrt(pp[mask]/yy[mask].sum())
    transfers = {"R": np.full(N, 1./R), "free": free}
    rows = {k: dict(status="OK", penalty_sse=0.) for k in ("R", "free", "template")}
    for name in DIMS:
        if name not in models:
            continue
        x, rows[name] = optimize(name, R, w[mask], weight, free[mask], optimizer=optimizer)
        if x is not None:
            transfers[name] = response(x, w, R)[0]
    T = y.mean(axis=0)
    selected = Y[:, mask]
    scale = float(yy[mask].sum())
    remainder = float(np.sum(abs(P[:, mask]*free[mask]-selected)**2)/scale)
    for name, row in rows.items():
        if row["status"] != "OK":
            continue
        pred = T[1:][mask] if name == "template" else P[:, mask]*transfers[name][mask]
        row["train_sse"] = float(np.sum(abs(pred-selected)**2)/scale)
        if name != "template":
            actual = float(np.sum(abs((transfers[name][mask]-free[mask])*weight)**2))
            require(np.isclose(row.get("structure_sse", actual), actual, atol=1.e-12, rtol=1.e-10)
                    and np.isclose(row["train_sse"], remainder+actual, atol=1.e-12, rtol=1.e-10),
                    "projection check failed")
            row["structure_sse"] = actual
    for a in [*transfers.values(), T, mask]:
        a.flags.writeable = False
    summary = dict(period_s=float(period), R=R, models=rows, harmonics=details,
                   kept_p_fraction=float(pp[mask].sum()/pp.sum()),
                   kept_q_fraction=float(yy[mask].sum()/yy.sum()), training_rows=len(p),
                   training_sha256=fingerprint(p, y))
    return Trained(period, R, mask, T, transfers, summary)
