"""Post-development ablations. The original R5-2 judgment is never recomputed here."""
from hashlib import sha256

import numpy as np
from scipy.linalg import expm

from . import CFG, CHANNELS, ROOT, Unavailable, fingerprint, require, strict_load
from .analysis import Lock, forecast
from .beats import HZ, N, Partition, state_flow, test_harmonics, train_harmonics
from .score import center, norm, score
from .synthetic import state_solution

PLAN = "6ae42947ea43536a96ed124958da359dc206b61b"
CONFIG = (ROOT/"examples/r5a/exploration.json").read_bytes()
DIGEST = sha256(CONFIG).hexdigest()
require(DIGEST == "1d58243de6e00557daf823f454470455fa1828b1259a824e5d3e9b1c62eb4923",
        "supplement config changed")
X = strict_load(CONFIG)


def unit(z):
    require(np.all(abs(z) > 1.e-12), "undefined phase")
    return z/np.abs(z)


def extras(obj, p, train_y, intervals_s):
    """Whole pressure input, training-only flow. No test-derived reference phase."""
    tr = obj.model
    n = len(train_y)
    require(n == tr.report["training_rows"] and len(intervals_s) == len(p), "inconsistent split")
    require(fingerprint(p[:n], train_y) == tr.report["training_sha256"], "not the locked training data")
    x = p[:n, 1:]
    y = train_y[:, 1:]
    x0 = x.mean(axis=0)
    T = tr.template[1:]
    z = p[n:, 1:]
    H = tr.transfers["RCR"]
    dx = center(x)
    dy = center(y)
    power = np.sum(abs(dx)**2, axis=0)
    mask = tr.mask
    require(np.all(power[mask] > 1.e-16), "insufficient training variation")
    scalar = float(np.vdot(dx[:, mask], dy[:, mask]).real/power[mask].sum())
    slopes = np.divide(np.sum(dx.conj()*dy, axis=0), power,
                       out=np.full(N, np.nan+0j), where=power > 1.e-16)
    periods = np.asarray(intervals_s)
    design = np.column_stack([np.ones(len(p)), periods, np.r_[periods[0], periods[:-1]]])

    def timed(a):
        return design[n:] @ np.linalg.lstsq(design[:n], a, rcond=None)[0]

    yp, xp = timed(y), timed(x)
    shifts = unit(z[:, :1]/x0[:1])**np.arange(1, N+1)
    rows = {
        "anchor_RCR": T+(z-x0)*H,
        "anchor_R": T+(z-x0)/tr.R,
        "anchor_scalar": T+(z-x0)*scalar,
        "anchor_free": T+(z-x0)*slopes,
        "duration": yp,
        "duration_RCR": yp+(z-xp)*H,
        "phase_only": T+(unit(z)*abs(x0)-x0)*H,
        "amplitude_only": T+(abs(z)*unit(x0)-x0)*H,
        "rotate_template": T*shifts,
    }
    # The supplement concerns AC alone. Keep the training DC template for the new rows.
    return {name: np.column_stack((np.full(len(z), tr.template[0]), val)) for name, val in rows.items()}


def ablation_scores(obj, extra, y):
    obj.verify()
    T, mask = obj.model.template, obj.model.mask
    data = {}
    for key, pred in {**obj.predictions, **extra}.items():
        m = score(pred, y, T, mask)["values"]
        blocks = np.array_split(np.arange(len(y)), X["quarters"])
        data[key] = dict(**{k: m[k] for k in ("E", "S_c", "S_delta", "common_error", "center_error", "gain")},
                         E_by_quarter=[score(pred[b], y[b], T, mask)["values"]["E"] for b in blocks])
    for k in ("S_c", "S_delta", "center_error"):
        a, b = data["RCR"][k], data["anchor_RCR"][k]
        require((a is None and b is None) or np.isclose(a, b, rtol=1.e-10, atol=1.e-12),
                "a constant correction changed beat tracking")
    return data


def fir(pressure, target_train, cut):
    """Fit causal ridge FIR in chunks. Intercept is not penalized."""
    count = X["taps"]
    require(cut >= 2*count and len(target_train) == cut, "invalid training size")
    design = np.lib.stride_tricks.sliding_window_view(pressure[:cut], count)
    mu = design.mean(axis=0)
    y = target_train[count-1:]
    y0 = y.mean()
    g = np.zeros((count, count))
    d = np.zeros(count)
    for i in range(0, len(y), 4096):
        a = np.ascontiguousarray(design[i:i+4096]-mu)
        g += a.T @ a
        d += a.T @ (y[i:i+4096]-y0)
    lam = X["ridge_relative"]*np.trace(g)/count
    require(lam > 0., "training pressure constant")
    coef = np.linalg.solve(g+lam*np.eye(count), d)
    return np.convolve(pressure, coef[::-1], mode="valid")[cut-count+1:] + (y0 - mu@coef)


def causal(p, y, part, obj):
    """No future pressure is required by any of the primary causal signals."""
    start = int(part.edges[0])
    signal = p[start:part.edges[-1]]
    cut = part.cut-start
    tr = obj.model
    fit = tr.report["models"]["RCR"]["parameters"]
    theta = fit["Rp"], fit["Rd"], fit["C"]
    dx = signal[:cut]-signal[:cut].mean()
    target = y[start:part.cut]
    gain = float(dx@(target-target.mean())/(dx@dx))
    return {
        "R": signal[cut:]/tr.R,
        "instant": target.mean()+gain*(signal[cut:]-signal[:cut].mean()),
        "continuous": state_flow(signal, *theta)[cut:],
        "reset": state_flow(signal, *theta, reset_edges=part.edges[:-1]-start)[cut:],
        "FIR": fir(signal, target, cut),
    }


def window_metrics(signals, truth):
    n = X["samples_per_window"]

    def value(x, y):
        stop = len(y)//n*n
        require(stop and len(x) == len(y), "whole-window check")
        a = x[:stop].reshape(-1, n)
        b = y[:stop].reshape(-1, n)
        ac = b-b.mean(axis=1, keepdims=True)
        e = a-b
        require(norm(ac) > 1.e-12, "constant windows")
        return dict(windows=len(a), tail=len(y)-stop, raw=norm(e)/norm(b),
                    within=norm(e-e.mean(axis=1, keepdims=True))/norm(ac))

    pad = max(abs(d) for d in X["offsets_ms"])
    return dict(models={k: value(v, truth) for k, v in signals.items()},
                timing={str(d): value(signals["continuous"][pad-d:len(truth)-pad-d], truth[pad:-pad])
                        for d in X["offsets_ms"]})


def one(p, y, part):
    def locked(q):
        pt = train_harmonics(p, part)
        px = test_harmonics(p, part)
        yt = train_harmonics(q, part)
        obj = forecast(pt, yt, px, part.period, state=(p, part), models=("RCR",))
        require("RCR" in obj.predictions, "no usable contract fit")
        extra = extras(obj, np.vstack([pt, px]), yt, np.diff(part.edges)/HZ)
        time = causal(p, q, part, obj)
        return obj, extra, time

    obj, ext, state = locked(y)
    fake = y.copy()
    fake[part.cut:] = np.nan
    again, ea, sa = locked(fake)
    sig = lambda a, b: Lock.digest({**a, **b})
    require(sig(ext, state) == sig(ea, sa) and obj.prediction_hash == again.prediction_hash
            and obj.model_hash == again.model_hash, "supplement leakage")
    return dict(held_out_blind=True, status="OK", original_model_sha256=obj.model_hash,
                original_RCR_sha256=fingerprint(obj.predictions["RCR"]),
                prediction_sha256=sig(ext, state),
                beats=ablation_scores(obj, ext, test_harmonics(y, part)),
                fixed_windows=window_metrics(state, y[part.cut:part.edges[-1]]))


def independent_reference():
    """Analytic pressure-driven counterfactual with memory vs instantaneous truth."""
    rng = np.random.default_rng(X["seed"])
    widths = rng.integers(240, 370, X["reference_beats"])
    edges = np.r_[0, widths.cumsum()]
    t = np.arange(edges[-1]+1)
    phase = 2*np.pi*np.interp(t, edges, np.arange(len(edges)))
    pressure = 80.+11*np.sin(phase)+4*np.sin(2*phase+.2)+7*np.sin(.002*t)
    rp, rd, c = (CFG["synthetic"]["truth"][0][k] for k in ("rp", "rd", "c"))
    advance = expm(np.array([[-(1./rp+1./rd)/c, 1./(rp*c), 0.], [0., 0., 1.], [0., 0., 0.]])/HZ)
    pc = np.empty_like(pressure)
    pc[0] = pressure[0]*rd/(rp+rd)
    for i, dp in enumerate(np.diff(pressure)):
        pc[i+1] = advance[0] @ [pc[i], pressure[i], HZ*dp]
    physical, static = (pressure-pc)/rp, pressure/(rp+rd)
    keep = state_flow(pressure, rp, rd, c)
    reset = state_flow(pressure, rp, rd, c, reset_edges=edges[:-1])
    result = {}
    start = int(edges[len(widths)//2])
    for name, truth in (("storage", physical), ("instantaneous", static)):
        result[name] = window_metrics({"continuous": keep[start:-1], "reset": reset[start:-1],
                                       "R": static[start:-1]}, truth[start:-1])["models"]
    return result


def phase_counterexample():
    """No changes to the physical waveform at all. Only an imposed common time origin."""
    rng = np.random.default_rng(X["seed"])
    n, period = X["reference_beats"], CFG["synthetic"]["period_s"]
    k = np.arange(1, N+1)
    delta = rng.standard_normal((n, 1))*X["jitter_sd_ms"]*.001
    rotations = np.exp(-2j*np.pi*delta*k/period)
    p = np.column_stack((np.full(n, 80.), rotations*(10/k)*np.exp(.4j*k)))
    results = {}
    for ch, c in zip(CHANNELS, CFG["synthetic"]["truth"], strict=True):
        q = state_solution(p, np.full(n, period), c["rp"], c["rd"], c["c"])
        obj = forecast(p[:n//2], q[:n//2], p[n//2:], period, models=("RCR",))
        extra = extras(obj, p, q[:n//2], np.full(n, period))
        rows = ablation_scores(obj, extra, q[n//2:])
        results[ch] = {key: rows[key] for key in ("RCR", "template", "rotate_template", "phase_only")}
    return results


def dev_supplement(directory):
    from tools.r5a.source import read_development
    from .beats import pressure_edges
    p, q, part, _ = read_development(directory)
    splits = {}
    for key in ("archive", "pressure"):
        try:
            use = part if key == "archive" else Partition.checked(pressure_edges(p), len(p))
            results = {ch: one(p, q[ch], use) for ch in CHANNELS}
            splits[key] = dict(status="OK", channels=results, partition=use.summary())
        except Unavailable as exc:
            if "leakage" in str(exc):
                raise
            splits[key] = dict(status="INVALID", reason=str(exc))
    return dict(schema="healthhub.r5a.ablation.v1", subject="716", source_kind="development",
                exploratory=True, plan=PLAN, supplementary_sha256=DIGEST, splits=splits)
