"""Post-lock scoring. No estimator calls or access to original measurement files."""
from dataclasses import dataclass

import numpy as np

from . import CFG, CHANNELS, MODELS, require
from .fit import M, N, Trained, validate_matrix

A = CFG["assessment"]
EPS = M["relative_norm_floor"]


def norm(z):
    return float(np.linalg.norm(z))


def center(y):
    return y-y.mean(axis=0)


def score(estimated, measured, template, mask):
    """Metrics and reasons for every undefined number. Never divide by a noise floor."""
    y = validate_matrix(measured, "test flow")
    require(estimated.shape == y.shape and template.shape == (N+1,) and
            mask.dtype == bool and mask.shape == (N,) and np.any(mask), "score shapes or empty mask")
    a, b = estimated[:, 1:][:, mask], y[:, 1:][:, mask]
    require(np.isfinite(a).all() and np.isfinite(estimated[:, 0]).all()
            and np.isfinite(template).all(), "invalid selected estimate")
    err = a-b
    residual = b-template[1:][mask]
    s = norm(b)
    missing = {}
    values = {}

    def ratio(key, top, denom, scale, *, transform=lambda x: x):
        if not np.isfinite(top):
            missing[key] = "undefined transfer outside mask"
        elif denom <= EPS*max(1., scale):
            missing[key] = "zero or degenerate denominator"
        else:
            value = float(transform(top/denom))
            require(np.isfinite(value), "nonfinite score")
            values[key] = value
            return
        values[key] = None

    ratio("E", norm(err), s, norm(y[:, 1:]))
    ratio("E_all10", norm(estimated[:, 1:]-y[:, 1:]), norm(y[:, 1:]), 1.)
    ratio("E_DC", norm(estimated[:, 0]-y[:, 0]), norm(y[:, 0]), 1.)
    ratio("gain", norm(err), norm(residual), s, transform=lambda x: 1-x)
    ratio("S_T", norm(err), norm(residual), s, transform=lambda x: 1-x*x)
    ratio("variation", norm(center(b)), s, 1.)
    ratio("S_c", norm(center(err)), norm(center(b)), s, transform=lambda x: 1-x*x)
    ratio("S_delta", norm(np.diff(err, axis=0)), norm(np.diff(b, axis=0)), s, transform=lambda x: 1-x*x)
    ratio("common_error", np.sqrt(len(y))*norm(err.mean(axis=0)), s, 1.)
    ratio("center_error", norm(center(err)), s, 1.)
    ratio("retained_test_fraction", s, norm(y[:, 1:]), 1., transform=lambda x: x*x)
    ratio("signed_DC_bias", float((estimated[:, 0]-y[:, 0]).real.mean()),
          abs(float(y[:, 0].real.mean())), 1.)
    if values["E"] is not None:
        require(np.isclose(values["E"]**2, values["common_error"]**2+values["center_error"]**2,
                           rtol=1.e-10, atol=1.e-13), "mean/variation decomposition")
    return dict(values=values, missing=missing)


def direction(errors):
    if any(errors.get(k) is None or not np.isfinite(errors[k]) or errors[k] < 0
           for k in ("R", "free", "RCR")):
        return dict(D=None, engineering=None, strict=None, reason="missing paired E")
    a, b = errors["RCR"]-A["free_factor"]*errors["free"], errors["RCR"]-A["R_factor"]*errors["R"]
    d = float(max(a, b))
    return dict(margin_free=float(a), margin_R=float(b), D=d, engineering=d <= 0., strict=d < 0.)


def pairing(n):
    """Use identical re-pairings for both channels and all locked models."""
    rng = np.random.default_rng(A["seed"])
    order = rng.permutation(n)
    angles = rng.uniform(0., 2*np.pi, n)
    size = A["block_beats"]
    blocks = np.split(np.arange(n), np.arange(size, n, size))
    blocks = [np.concatenate([blocks[i] for i in rng.permutation(len(blocks))])
              for _ in range(A["block_draws"])]
    return order, angles, blocks


def shift_targets(y, order, angles):
    shifted = y.astype(complex, copy=True)
    shifted[:, 1:] *= np.exp(1j*angles[:, None]*np.arange(1, N+1))
    return y[order], shifted


def quantiles(a):
    x = np.asarray(a, dtype=float)
    ok = np.isfinite(x)
    return dict(draws=len(x), undefined=int((~ok).sum()),
                reason="degenerate resample" if not ok.all() else "",
                **{key: float(np.quantile(x[ok], q)) if ok.any() else None
                   for key, q in (("q025", .025), ("median", .5), ("q95", .95), ("q975", .975))})


def controls(pred, y, T, mask):
    order, angles, blocks = pairing(len(y))
    row, phase = shift_targets(y, order, angles)
    changes = {}
    wanted = ("E", "S_c", "S_delta")
    for key, alt in (("shuffle", row), ("phase", phase)):
        m = score(pred, alt, T, mask)["values"]
        changes[key] = {k: m[k] for k in wanted}
    # Block permutation of test deviations around the frozen training template.
    truth, forecast = y[:, 1:][:, mask], pred[:, 1:][:, mask]
    t = T[1:][mask]
    dy = truth-t
    variance, mag = norm(center(truth)), norm(truth)
    ac = center(forecast)
    errors, skills = [], []
    for perm in blocks:
        alt = t + dy[perm]
        errors.append(norm(forecast-alt)/mag if mag > EPS else None)
        skills.append(1-(norm(ac-center(alt))/variance)**2 if variance > EPS*max(mag, 1.) else None)
    changes["blocks"] = dict(E=quantiles(errors), S_c=quantiles(skills))
    return changes


def diagnostic(values, negative):
    c = negative["blocks"]["S_c"]["q95"]
    necessary = ("variation", "gain", "S_c", "S_delta")
    if c is None or any(values[k] is None for k in necessary):
        return dict(status="UNAVAILABLE", supported=None, reason="degenerate variation or reference")
    if values["variation"] < A["beat_signal_floor"]:
        return dict(status="WEAK", supported=None, reason="centred flow energy too small")
    tests = dict(template=values["gain"] > A["min_template_gain"],
                 centred=values["S_c"] > A["min_center_skill"],
                 adjacent=values["S_delta"] > A["min_delta_skill"],
                 blocks=values["S_c"] > c)
    return dict(status="OK", supported=all(tests.values()), checks=tests)


@dataclass(frozen=True)
class Evaluation:
    trained: Trained
    predictions: dict
    y: np.ndarray


def summarize(e: Evaluation):
    result = {}
    for key, pred in e.predictions.items():
        s = score(pred, e.y, e.trained.template, e.trained.mask)
        s["controls"] = controls(pred, e.y, e.trained.template, e.trained.mask)
        s["tracking"] = diagnostic(s["values"], s["controls"])
        result[key] = s
    return result


def gather(channels):
    """Average ratios (never pool beats or silently drop one channel)."""
    if any(c not in channels for c in CHANNELS):
        return dict(values={}, direction=direction({}), tracking=None, reason="missing channel")
    common = set.intersection(*(set(channels[c]) for c in CHANNELS))
    values = {}
    for key in sorted(common):
        values[key] = {}
        for metric in channels[CHANNELS[0]][key]["values"]:
            pair = [channels[c][key]["values"][metric] for c in CHANNELS]
            values[key][metric] = None if None in pair else float(np.mean(pair))
    tracking = [channels[c].get("RCR", {}).get("tracking", {}).get("supported") for c in CHANNELS]
    return dict(values=values, direction=direction({k: v["E"] for k, v in values.items()}),
                tracking=None if None in tracking else all(tracking))


def resample_stats(e, indices):
    """Vectorised paired circular moving blocks. No refitting and no seam differences."""
    y = e.y[:, 1:][:, e.trained.mask]

    def squares(x):
        return np.sum(x.real*x.real+x.imag*x.imag, axis=1)

    def resquare(x):
        return np.sum(squares(x)[indices], axis=1)

    def centered_squares(x):
        return resquare(x)-squares(np.sum(x[indices], axis=1))/indices.shape[1]

    power = resquare(y)
    variation = centered_squares(y)
    scores = {}
    for key in ("R", "RCR", "free", "template"):
        error = e.predictions[key][:, 1:][:, e.trained.mask]-y
        with np.errstate(divide="ignore", invalid="ignore"):
            scores[key] = np.where(power > EPS**2, np.sqrt(resquare(error)/power), np.nan)
            if key == "RCR":
                # Quadratic cancellation becomes material for near-identical repeats.
                scores["S_c"] = np.where(variation > 1.e-12*power,
                                         1.-centered_squares(error)/variation, np.nan)
    return scores


def bootstrap(pair):
    if any(k not in pair or not set(("R", "RCR", "free", "template")) <= set(pair[k].predictions)
           for k in CHANNELS):
        return dict(status="UNAVAILABLE", reason="incomplete model pair")
    n, = {len(e.y) for e in pair.values()}
    count = A["paired_bootstrap_draws"]
    result = {}
    for size in A["bootstrap_lengths"]:
        rng = np.random.default_rng(A["seed"]+size)
        starts = rng.integers(n, size=(count, (n+size-1)//size))
        pieces = {}
        for i in range(0, count, 24):
            it = starts[i:i+24]
            ids = ((it[:, :, None]+np.arange(size)) % n).reshape(len(it), -1)[:, :n]
            stats = [resample_stats(pair[c], ids) for c in CHANNELS]
            mean = {key: (stats[0][key]+stats[1][key])/2. for key in stats[0]}
            diff = np.maximum(mean["RCR"]-A["free_factor"]*mean["free"],
                              mean["RCR"]-A["R_factor"]*mean["R"])
            metrics = {"D": diff, "E_RCR_minus_template": mean["RCR"]-mean["template"],
                       "E_RCR_minus_R": mean["RCR"]-mean["R"], "S_c": mean["S_c"],
                       "S_c_column3": stats[0]["S_c"], "S_c_column4": stats[1]["S_c"]}
            for k, a in metrics.items():
                pieces.setdefault(k, []).extend(a)
        result[str(size)] = {key: quantiles(values) for key, values in pieces.items()}
    return dict(status="OK", durations_beats=result)
