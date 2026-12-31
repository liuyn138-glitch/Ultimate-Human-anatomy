"""Synthetic fixtures, generated without the estimator's impedance formula."""
import numpy as np

from . import CFG, CHANNELS, require
from .beats import N
from .score import norm

S = CFG["synthetic"]


def row_fixture():
    """The published R5A challenge. No fitted response is taken from a test row."""
    rng = np.random.default_rng(S["fixture_seed"])
    k = np.arange(1, N+1)
    z = rng.standard_normal(200)
    p = np.column_stack((np.full(200, 80.), (1+.01*z[:, None])*(10/k))).astype(complex)
    q = p/80.
    order = rng.permutation(100)
    theta = rng.uniform(0., 2*np.pi, 100)
    shuffled = q[100:][order]
    phase = q[100:].copy()
    phase[:, 1:] *= np.exp(1j*theta[:, None]*k)
    return p, q, shuffled, phase


def row_test():
    p, q, shuffled, phase = row_fixture()
    R = float(p[:100, 0].real.mean()/q[:100, 0].real.mean())
    yhat, template = p[100:, 1:]/R, q[:100, 1:].mean(axis=0)
    errors = {}
    for key, target, pred in (("paired", q[100:], yhat), ("shuffle", shuffled, yhat),
                               ("phase", phase, yhat), ("template", q[100:], template)):
        truth = target[:, 1:]
        errors[key] = norm(pred-truth)/norm(truth)
    return dict(seed=S["fixture_seed"], R=R, errors=errors, train=100, test=100)


def ar_noise(z, rho):
    y = z.copy()
    for b in range(1, len(y)):
        y[b] = rho*y[b-1]+np.sqrt(1-rho*rho)*z[b]
    return y


def forcing(rng, sd, n):
    """A shared, phase-registered pressure with coherent and shape variation."""
    k = np.arange(1, N+1)
    z = ar_noise(rng.standard_normal((n, 3+N)), .65)
    phase = -.62*k + .1*k**1.3
    ac = (10/k**1.24)*np.exp(1j*phase)
    modulation = (1+sd*(.77*z[:, :1]+.32*z[:, 3:]))*np.exp(
        1j*sd*(.15*k*z[:, 1:2]+.13*z[:, 3:]))
    p = np.column_stack((S["base_pressure"]*(1+.18*sd*z[:, 2]), ac*modulation))
    return p


def state_solution(p, periods, rp, rd, compliance, *, pressure_zero=0., delay_s=0.,
                   lowpass_hz=None):
    """Solve capacitor balance by harmonic, then take inlet flow from the pressure drop."""
    s = 2j*np.pi*np.arange(N+1)/np.asarray(periods)[:, None]
    pa = p.copy()
    pa[:, 0] -= pressure_zero
    pc = (pa/rp)/(s*compliance+1./rp+1./rd)
    flow = (pa-pc)/rp
    if lowpass_hz is not None:
        flow /= 1+s/(2*np.pi*lowpass_hz)
    return flow*np.exp(-s*np.broadcast_to(delay_s, (len(p),))[:, None])


def example(case, seed=None):
    require(case in ("low", "high", "independent"), "unknown synthetic condition")
    n = S["beats"]
    sd = S["low_sd"] if case == "low" else S["high_sd"]
    rng = np.random.default_rng(S["seed"] if seed is None else seed)
    p = forcing(rng, sd, n)
    q, periods = {}, np.full(n, S["period_s"])
    for ch, truth in zip(CHANNELS, S["truth"], strict=True):
        drive = forcing(rng, sd, n) if case == "independent" else p
        q[ch] = state_solution(drive, periods, truth["rp"], truth["rd"], truth["c"])
    return p, q, S["period_s"]


def challenge(factor, value, repeat):
    """Isolate each nuisance, using paired random draws across levels and factors."""
    c = S["challenge"]
    require(factor in ("clean", "delay_ms", "pressure_zero_mmHg", "lowpass_hz", "clock_ppm",
                       "noise_fraction", "hr_fraction"), "unknown perturbation")
    n = S["beats"]
    rng = np.random.default_rng(S["seed"]+100+repeat)
    p = forcing(rng, S["high_sd"], n)
    beats = np.arange(n)
    base = S["period_s"]
    amount = lambda key: value if key == factor else 0.
    periods = base*(1.+amount("hr_fraction")*np.sin(2*np.pi*beats/27.))
    times = np.r_[0., periods.cumsum()[:-1]]
    delays = amount("delay_ms")*.001+amount("clock_ppm")*1.e-6*times
    truth = S["truth"][0]
    q = state_solution(p, periods, truth["rp"], truth["rd"], truth["c"],
                       pressure_zero=amount("pressure_zero_mmHg"), delay_s=delays,
                       lowpass_hz=amount("lowpass_hz") or None)
    re, im = (ar_noise(rng.standard_normal((n, N)), c["ar1"]) for _ in range(2))
    # Noise scales are fixed by the analytic nominal drive, never held-out flow.
    z = (re+1j*im)/np.sqrt(2)
    nominal = np.column_stack((np.array([80.]), (10./np.arange(1, N+1)**1.24)[None, :])).astype(complex)
    amp = abs(state_solution(nominal, [base], truth["rp"], truth["rd"], truth["c"])[0, 1:])
    q[:, 1:] += amount("noise_fraction")*z*amp
    return p, q, float(np.median(periods[:n//2])), dict(duration_s=float(times[-1]+periods[-1]),
               first_delay_ms=float(1000*delays[0]), last_delay_ms=float(1000*delays[-1]),
               training_period_s=float(np.median(periods[:n//2])))


def common_clock():
    """R3 lossless matched pressure example. Not an additional real channel."""
    cfg = S["r3"]
    x = np.array(cfg["x_m"])
    c1, c2 = cfg["speed_m_s"]
    td = x[1]/c1+cfg["delay_s"]
    t = np.arange(501)*1.e-4
    rows, pairs = [], []
    for c in (c1, c2):
        delay = td-x[1]/c
        arrival = x/c+delay
        rows.append(dict(speed=c, delay_ms=delay*1e3, arrival_ms=(arrival*1e3).tolist(),
                         difference_ms=float(np.diff(arrival)[0]*1e3),
                         recovered_speed=float(np.diff(x)[0]/np.diff(arrival)[0])))
        pairs.append(np.exp(-((t[None, :]-arrival[:, None])/.003)**2))
    J = np.column_stack((-x/c1**2, np.ones(2)))
    return dict(rows=rows, ranks=[int(np.linalg.matrix_rank(J[-1:])), int(np.linalg.matrix_rank(J))],
                max_pressure_difference=np.max(abs(pairs[0]-pairs[1]), axis=1).tolist(),
                independent_clocks_jacobian_rank=int(np.linalg.matrix_rank(np.column_stack((J[:, 0], np.eye(2))))),
                independent_clocks_unknowns=3)
