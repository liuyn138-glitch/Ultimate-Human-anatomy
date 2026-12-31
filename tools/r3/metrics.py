"""Metrics on the original time axis. No best shift, rescaling or data-dependent cropping."""
import csv
import hashlib
import math

import numpy as np

from hh.pulse.physics import require


def digest(data):
    data = np.ascontiguousarray(data, dtype="<f8")
    return hashlib.sha256(data.tobytes()).hexdigest()


def csv_table(path, rows):
    if not rows:
        raise ValueError("empty table")
    with path.open("x", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def peak(t, y):
    """Three-point vertex when the maximum is internal, evenly spaced samples."""
    i = int(np.argmax(y))
    x, value = t[i], y[i]
    if 0 < i < len(t)-1:
        a, b, c = y[i-1:i+2]
        if a-2*b+c < 0:
            fraction = .5*(a-c)/(a-2*b+c)
            x = t[i]+fraction*(t[i+1]-t[i])
            value = b+.25*(c-a)*fraction
    return float(x), float(value)


def rms(values):
    return float(np.sqrt(np.mean(np.asarray(values, dtype=float)**2)))


def relative(y, truth):
    """L2 on AC only. Store the uncentered dimensional RMS alongside it."""
    base = rms(truth-np.mean(truth))
    error = y-truth
    return dict(rms_abs=rms(error), max_abs=float(abs(error).max()), mean_bias=float(np.mean(error)),
                rms_ac_relative=rms(error-np.mean(error))/base if base > 1e-12 else None)


def tone(v, k=1):
    """Signed complex sine coefficient of an endpoint-exclusive cycle."""
    if k < 1 or k*2 >= len(v):
        raise ValueError("frequency outside resolvable range")
    return complex(2j*np.fft.rfft(v)[k]/len(v))


def harmonic(y, ref, hz):
    if abs(ref) <= 1e-12 or abs(y) <= 1e-12:
        return dict(magnitude_abs=abs(y-ref), gain_ratio=None, phase_deg=None, lag_ms=None)
    angle = float(np.angle(y/ref))
    return dict(magnitude_abs=float(abs(y-ref)), gain_ratio=float(abs(y/ref)),
                phase_deg=math.degrees(angle), lag_ms=-angle*1000/(2*math.pi*hz))


def waveform(t, y, ref, *, closed=False):
    """'closed' marks a final duplicate phase, excluded from Fourier projection only."""
    require(y.shape == ref.shape == t.shape and np.isfinite(y+ref).all(), "bad time sequences")
    p, value = peak(t, y)
    x, truth = peak(t, ref)
    dt = float(t[1]-t[0])
    a, b = (y[:-1], ref[:-1]) if closed else (y, ref)
    return dict(**relative(y, ref), peak=value, reference_peak=truth, peak_s=p, reference_peak_s=x,
                peak_error_abs=value-truth, peak_error_relative=value/truth-1 if abs(truth) > 1e-12 else None,
                peak_difference_ms=1000*(p-x),
                fundamental=harmonic(tone(a), tone(b), 1/(dt*len(a))))


def order(err1, err2):
    return math.log2(err1/err2) if err1 > 0 and err2 > 0 else None


def comparison_grid(cfg, section):
    ns = cfg["pulse"]["cells"] if section.startswith("A-") else cfg["solver"]["cells"]
    return [(n, 1) for n in ns]+[(ns[-1], div) for div in cfg["solver"]["dt_divisors"][1:]]


def differences(windows, ns):
    """Successive differences on common native times when possible, using [0,T)."""
    rows = []
    for kind, keys in (("dx", [(n, 1) for n in ns]), ("dt", [(ns[-1], div) for div in (1, 2, 4)])):
        previous = None
        for i, (a, b) in enumerate(zip(keys, keys[1:])):
            w, refined = windows[a], windows[b]
            t = w.time[:-1]
            # Interpolate the fine trace to the coarse native samples, never register waves.
            diff = w.stations()[:-1]-refined.stations(t)
            difference = {f"{station}_{field}": rms(diff[:, j, k])
                          for j, station in enumerate(("in", "mid", "out")) for k, field in enumerate(("p", "q"))}
            orders = {k: order(previous[k], value) if previous else None for k, value in difference.items()}
            rows.append(dict(vary=kind, base=a, refined=b, rms_SI=difference, adjacent_log2_ratio=orders))
            previous = difference
    return rows


def published_errors(a, ref, *, count=1100):
    """Boileau equations 10-13 on an unshifted [p, Q, Δr, Δp] table, in percent."""
    require(a.shape == ref.shape == (count, 4) and np.isfinite(a+ref).all(), "benchmark length")
    result = {}
    for i, field in enumerate(("p", "q", "dr", "dp")):
        x, y = a[:, i], ref[:, i]
        scale = y if i == 0 else y.max()
        require(np.min(scale) > 0, "nonpositive normalization")
        difference = (x-y)/scale
        result[field] = dict(RMS=100*rms(difference), MAX=float(100*abs(difference).max()),
                             SYS=float(100*(x.max()-y.max())/y.max()),
                             DIAS=float(100*(x.min()-y.min())/(y.min() if i == 0 else y.max())))
    return result


def carotid_columns(stations, tube):
    p, q, a = stations[:, 1, :].T
    return np.column_stack((p/1000, q*1e6, 1000*(np.sqrt(a/np.pi)-tube.radius),
                            (stations[:, 0, 0]-stations[:, 2, 0])/1000))


def labeled_trace(t, fields):
    for time, f in zip(t, fields, strict=True):
        yield {"t_s": time, **{f"{station}_{key}": f[j, k]
                               for j, station in enumerate(("in", "mid", "out"))
                               for k, key in enumerate(("p_Pa", "Q_m3_s", "A_m2"))}}
