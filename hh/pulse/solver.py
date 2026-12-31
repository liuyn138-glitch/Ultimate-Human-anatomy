"""Validated single-branch runs, state snapshots and independent volume accounts."""
from dataclasses import dataclass
import math

import numpy as np

from .kernel import integrate
from .physics import Load, Tube, finite, protocol, require


def positive_count(n, name):
    require(type(n) is int and n > 0, "invalid "+name)


def sinusoids(mean, waves, period=1.):
    """Prescribed SI mean and (harmonic, signed amplitude, phase in radians)."""
    waves = tuple(tuple(row) for row in waves)
    require(finite(period) and period > 0 and finite(mean), "bad period or mean")
    for k, amplitude, phase in waves:
        positive_count(k, "harmonic index")
        require(finite(amplitude) and finite(phase), "bad tone")

    def evaluate(t):
        data = np.full_like(t, mean, dtype=float)
        for k, amplitude, phase in waves:
            data += amplitude*np.sin(2*np.pi*k*t/period+phase)
        return data

    return evaluate


def volume_account(trace, receipts, cap):
    """Columns A,Q at 0/mid/L, pc, integrated tube volume, qd. Receipts in m³."""
    if not (len(trace) == len(receipts)+1 and np.isfinite(trace).all() and
            np.isfinite(receipts).all() and (receipts[:, 3] >= abs(receipts[:, 0])*(1-1e-14)).all()):
        raise ValueError("invalid ledger")
    fi, fr, fd, absolute = receipts.T
    pipe = np.diff(trace[:, 7])-(fi-fr)
    bed = cap*np.diff(trace[:, 6])-(fr-fd)
    combined = np.diff(trace[:, 7])+cap*np.diff(trace[:, 6])-(fi-fd)
    scale = float(absolute.sum())
    totals = {"absolute_input_m3": scale}
    for name, residual in zip(("pipe", "bed", "total"), (pipe, bed, combined), strict=True):
        prefix = residual.cumsum()
        values = dict(step=float(abs(residual).max()), prefix=float(abs(prefix).max()),
                      final=float(prefix[-1]), l1=float(abs(residual).sum()))
        totals[name] = dict(m3=values, relative={k: v/scale for k, v in values.items()} if scale else None)
    return totals


def require_conservation(account, cfg):
    for label in ("pipe", "bed", "total"):
        row = account[label]
        for key, cutoff in (("step", "step_relative"), ("prefix", "prefix_relative"),
                            ("final", "volume_relative")):
            if row["relative"] is not None:
                require(abs(row["relative"][key]) <= cfg[cutoff], "volume drift "+label+" "+key)
            else:
                require(abs(row["m3"][key]) <= 1e-16, "rest drift "+label+" "+key)


def sampled_balance(trace, dt, cap, pv, samples):
    """Resample a separate set of instantaneous end values. No RK receipts used."""
    positive_count(samples, "sampling intervals")
    n = len(trace)-1
    t = np.linspace(0, n, samples+1)
    q0, ql, pc, volume, qd = [np.interp(t, np.arange(n+1), trace[:, k]) for k in (1, 5, 6, 7, 8)]
    storage = cap*(pc-pv)
    step = dt*n/samples
    denom = step*.5*np.sum(abs(q0[1:])+abs(q0[:-1]))
    data = dict(intervals=samples, dt_s=step)
    for name, mass, flux in (("pipe", volume, q0-ql), ("bed", storage, ql-qd),
                             ("total", volume+storage, q0-qd)):
        r = mass[1:]-mass[0]-.5*step*np.cumsum(flux[1:]+flux[:-1])
        data[name] = dict(end_m3=float(r[-1]), prefix_m3=float(abs(r).max()),
                          prefix_relative=float(abs(r).max()/denom) if denom else None)
    return data


@dataclass
class Window:
    tube: Tube
    load: Load
    state: np.ndarray
    pc: float
    trace: np.ndarray
    dt: float
    receipts: np.ndarray
    frames: np.ndarray
    frame_indices: np.ndarray
    diagnostics: dict

    @property
    def time(self):
        return np.arange(len(self.trace))*self.dt

    def stations(self, times=None):
        """Columns per station are p, Q, A. Sample conservative values before wall law."""
        a, q = self.trace[:, :6:2], self.trace[:, 1:6:2]
        if times is not None:
            ts = np.asarray(times, dtype=float)
            require(ts.ndim == 1 and np.isfinite(ts).all() and ts.min() >= 0 and
                    ts.max() <= self.time[-1]*(1+1e-14), "sample outside window")
            def resample(v):
                return np.stack([np.interp(ts, self.time, col) for col in v.T], axis=1)
            a, q = resample(a), resample(q)
        p = pressure(self.tube, a)
        return np.stack((p, q, a), axis=-1)

    def profiles(self, times, x):
        """Return (time, x, [A,Q]); interpolate across saved cell averages and solved endpoints."""
        t = np.asarray(times)
        x = np.asarray(x)
        require(x.ndim == t.ndim == 1 and 0 <= x.min() <= x.max() <= self.tube.length,
                "position outside vessel")
        indices = self.frame_indices
        knots = indices*self.dt
        require(len(knots) and knots[0]-1e-14 <= t.min() <= t.max() <= knots[-1]+1e-14,
                "missing snapshots")
        m = self.state.shape[1]
        positions = np.r_[0., (np.arange(m)+.5)*self.tube.length/m, self.tube.length]
        results = []
        for k in range(2):
            cells = np.column_stack((self.trace[indices, k], self.frames[:, k], self.trace[indices, k+4]))
            samples = np.stack([np.interp(x, positions, row) for row in cells])
            results.append(np.stack([np.interp(t, knots, col) for col in samples.T], axis=1))
        return np.stack(results, axis=-1)

    def save(self, path):
        with path.open("xb") as file:
            np.savez_compressed(file, dt_s=self.dt, trace=self.trace, receipts=self.receipts,
                                state=self.state, pc_Pa=self.pc, frames=self.frames,
                                indices=self.frame_indices)


def pressure(tube, area):
    require(np.all(np.isfinite(area) & (area > 0)), "invalid observed area")
    return tube.pref+2*tube.density*tube.cd**2*(np.sqrt(area/tube.ad)-1)


def initial(tube, load, n, *, pressure_pa=None, q=0., pc=None):
    positive_count(n, "cell count")
    require(n >= 6 and n % 2 == 0, "need at least six and even cells")
    p = tube.pref if pressure_pa is None else pressure_pa
    pc = load.pv if pc is None else pc
    require(finite(q) and finite(pc), "invalid initial state")
    return np.array([np.full(n, tube.area(p)), np.full(n, q, dtype=float)]), float(pc)


class SimulationError(ValueError):
    def __init__(self, message, detail):
        self.detail = detail
        super().__init__(message)


def solve(tube, load, inlet, drive, start, duration, speed, *, divisor=1, steps=None,
          snapshots=(), cfg=None, cycle=1):
    cfg = protocol()["solver"] if cfg is None else cfg
    require(isinstance(tube, Tube) and isinstance(load, Load), "invalid model objects")
    require(inlet in ("q", "p") and callable(drive), "one pressure or flow drive required")
    positive_count(divisor, "time divisor")
    require(finite(duration) and duration > 0 and finite(speed) and speed > 0, "invalid horizon")
    state, pc = start
    y = np.array(state, dtype=float, order="C", copy=True)
    require(y.ndim == 2 and y.shape[0] == 2 and np.isfinite(y).all() and finite(pc),
            "non-finite initial data")
    n = y.shape[1]
    require(n >= 6 and n % 2 == 0 and y[0].min() > 0, "invalid grid or initial area")
    ad, cd, rho = tube.ad, tube.cd, tube.density
    dx = tube.length/n
    if steps is None:
        steps = math.ceil(duration*speed/(cfg["design_cfl"]*dx))*divisor
    positive_count(steps, "time steps")
    dt = duration/steps
    require(speed*dt/dx <= cfg["fail_cfl"], "CFL exceeds design limit")
    if load.kind == "rcr":
        require(dt/(load.cap*load.rd) <= cfg["max_relaxation_step"], "stiff RCR step")
    snap = np.asarray(snapshots, dtype=float)
    require(snap.ndim == 1 and np.isfinite(snap).all() and np.all((snap >= 0) & (snap <= duration)),
            "invalid snapshot time")
    k = snap/dt
    indices = np.unique(np.r_[np.floor(k), np.ceil(k)]).astype(np.int64)
    indices = indices[indices <= steps]
    forcing = np.ascontiguousarray(drive(np.linspace(0., duration, 2*steps+1)), dtype=float)
    require(forcing.shape == (2*steps+1,) and np.isfinite(forcing).all(), "invalid drive samples")
    flags = (int(inlet == "p"), ("absorb", "resistor", "rcr").index(load.kind), cfg["max_newton"])
    constants = tuple(float(x) for x in (ad, cd, rho, tube.pref, tube.drag, load.rp, load.rd,
                                         load.cap, load.pv, cfg["bc_scaled_abs"], cfg["limit_mach"], dx, dt))
    diag = np.array([0., 0., 0., 0., ad*1e30, 0., cfg["fail_cfl"], cfg["max_relaxation_step"], 0.])
    trace = np.empty((steps+1, 9))
    receipts = np.empty((steps, 4))
    frames = np.empty((len(indices), 2, n))
    try:
        end = integrate(y, pc, forcing, constants, flags, diag, trace, receipts, frames, indices)
        ledger = volume_account(trace, receipts, load.cap)
        require_conservation(ledger, cfg)
        require(trace[:, :6:2].min() > 0, "non-positive sampled area")
    except (ValueError, ArithmeticError) as exc:
        raise SimulationError(str(exc), dict(cycle=cycle, index=int(diag[8]), time_s=float(diag[8]*dt),
                                             dt_s=dt, cells=n, inlet=inlet, message=str(exc))) from exc
    difference = float(max(np.max(abs(y[0]-state[0]))/ad, np.max(abs(y[1]-state[1]))/(ad*cd),
                           abs(pc-end)/(rho*cd**2)))
    info = dict(cycle=cycle, cells=n, steps=steps, dt_s=dt, dx_m=dx, max_iterations=int(diag[0]),
                max_bc_scaled=float(diag[1]), max_cfl=float(diag[2]), max_drag_dt=float(diag[3]),
                min_area_m2=float(diag[4]), max_cell_mach=float(diag[5]), closure=difference, volume=ledger)
    return Window(tube, load, y, end, trace, dt, receipts, frames, indices, info)


def periodic(tube, load, inlet, drive, start, period, speed, *, divisor=1, minimum=2,
             retain=(), cfg=None):
    """Stop at a full-state periodic fixed point, keeping requested cycles even before convergence."""
    cfg = protocol()["solver"] if cfg is None else cfg
    positive_count(minimum, "minimum cycles")
    histories, saved = [], {}
    boundary = np.array(drive(np.array([0., period])))
    require(boundary.shape == (2,) and np.allclose(boundary[0], boundary[1], rtol=1e-12, atol=1e-15),
            "nonperiodic drive")
    for cycle in range(1, cfg["max_cycles"]+1):
        w = solve(tube, load, inlet, drive, start, period, speed, divisor=divisor, cycle=cycle, cfg=cfg)
        start = w.state, w.pc
        histories.append(w.diagnostics)
        if cycle in retain:
            saved[cycle] = w
        if cycle >= minimum and w.diagnostics["closure"] < cfg["periodic_scaled"]:
            return w, histories, saved
    raise SimulationError("periodic convergence failure", dict(cycles=len(histories), history=histories))
