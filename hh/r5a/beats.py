"""Time-domain front end. No detector, trend or estimator needs test flow."""
from dataclasses import dataclass

import numpy as np
from scipy.signal import find_peaks, lfilter

from . import CFG, require

ACQ = CFG["acquisition"]
N = len(CFG["harmonics"])
HZ = ACQ["hz"]


def vector(a, name):
    y = np.asarray(a)
    require(y.ndim == 1 and y.dtype.kind in "fiu" and len(y) and np.isfinite(y).all(),
            "missing, non-finite or non-vector " + name)
    return y.astype(float, copy=False)


def samples(t):
    t = vector(t, "time")
    require(len(t) >= 2 and np.max(np.abs(np.diff(t) - 1/HZ)) <= ACQ["step_tolerance_s"],
            "time step must be 1 ms in seconds")
    return t


def flows(y, unit):
    require(unit == CFG["units"]["file_flow"], "file flow unit must be mL/min")
    return vector(y, "flow") / 60.


def valid_lengths(intervals):
    low, high = ACQ["interval_ms"]
    widths = vector(intervals, "beat intervals")
    require(len(widths) >= ACQ["min_beats"], "too few complete beats")
    require(np.all((widths >= low) & (widths <= high)), "interval outside 150 to 600 ms")


@dataclass(frozen=True)
class Partition:
    edges: np.ndarray
    total: int

    @classmethod
    def checked(cls, edges, count):
        e = np.asarray(edges)
        require(e.ndim == 1 and e.dtype.kind in "iu" and len(e) >= 2, "integer edges required")
        require(np.all((e >= 0) & (e < count)), "edges outside signal")
        e = np.array(e, dtype=np.int64, copy=True)
        valid_lengths(np.diff(e))
        e.flags.writeable = False
        return cls(e, count)

    @property
    def n(self):
        return len(self.edges)-1

    @property
    def half(self):
        return self.n//2

    @property
    def cut(self):
        return int(self.edges[self.half])

    @property
    def period(self):
        return float(np.median(np.diff(self.edges[:self.half+1]))/HZ)

    def summary(self):
        return dict(beats=self.n, train=self.half, test=self.n-self.half,
                    training_period_s=self.period, unused_before=int(self.edges[0]),
                    unused_after=int(self.total-self.edges[-1]))


def archive_partition(time_s, marks_s):
    t = samples(time_s)
    m = vector(marks_s, "annotated beat times")
    require(m.min() >= t[0]-0.0005 and m.max() < t[-1]+0.0005, "marks outside signal")
    return Partition.checked(np.rint((m-t[0])*HZ).astype(np.int64), len(t))


def pressure_edges(p):
    """Offline on supplied pressure only. No reference to archive marks."""
    p = vector(p, "pressure")
    cfg = ACQ["pressure_only"]
    d = cfg["rise_ms"]
    points, _ = find_peaks(p[d:]-p[:-d], height=cfg["min_rise_mmHg"], distance=cfg["distance_ms"])
    return points+d//2


def harmonics(signal, edges):
    """For each [a,b) compute mean + Re(sum z_k exp(+i k phase))."""
    y = vector(signal, "signal")
    e = np.asarray(edges)
    require(e.ndim == 1 and len(e) >= 2 and e.dtype.kind in "iu" and
            np.all((e >= 0) & (e <= len(y))) and np.all(np.diff(e.astype(np.int64)) > 2*N),
            "bad Fourier windows")
    result = np.empty((len(e)-1, 1+N), dtype=np.complex128)
    for i, (a, b) in enumerate(zip(e[:-1], e[1:], strict=True)):
        piece = y[a:b]
        result[i] = np.fft.rfft(piece)[:N+1] / len(piece)
    result[:, 1:] *= 2
    return result


def train_harmonics(signal, part):
    """No test boundary sample in the training array, even for the last beat."""
    return harmonics(np.asarray(signal)[:part.cut], part.edges[:part.half+1])


def test_harmonics(signal, part):
    require(len(signal) == part.total, "wrong held-out record length")
    return harmonics(np.asarray(signal)[part.cut:], part.edges[part.half:]-part.cut)


def state_flow(pressure, rp, rd, compliance, *, reset_edges=None, dt=1/HZ):
    """Continuous RCR response to a piecewise-linear pressure, sampled at nodes.

    With a=(1/Rp+1/Rd)/C, g=Rd/(Rp+Rd), h=a*dt:
    Pc[n+1] = exp(-h) Pc[n] + g[(m-exp(-h))P[n]+(1-m)P[n+1]],
    m=(1-exp(-h))/h. Pc[0]=g P[0]. Resets use pressure only.
    """
    p = vector(pressure, "pressure")
    require(all(np.isfinite(x) and x > 0 for x in (rp, rd, compliance, dt)), "invalid RCR state")
    g, h = rd/(rp+rd), (1/rp+1/rd)*dt/compliance
    a = np.exp(-h)
    require(np.isfinite(h) and 0 <= a < 1, "unresolved state time constant")
    m = -np.expm1(-h)/h
    new = 1.-m if h > 1.e-5 else h*(.5-h*(1/6-h/24))
    old = -np.expm1(-h)-new
    starts = np.array([0], dtype=int)
    if reset_edges is not None:
        e = np.asarray(reset_edges)
        require(e.ndim == 1 and e.dtype.kind in "iu" and e.size and np.all((e >= 0) & (e < len(p)))
                and np.all(np.diff(e.astype(np.int64)) > 0), "invalid reset edges")
        starts = np.union1d(starts, e).astype(int)
    pc = np.empty_like(p)
    for i, j in zip(starts, np.r_[starts[1:], len(p)], strict=True):
        pc[i:j] = lfilter([g*new, g*old], [1., -a], p[i:j], zi=[g*(1-new)*p[i]])[0]
    q = (p-pc)/rp
    require(np.all(np.isfinite(q)), "non-finite state output")
    return q
