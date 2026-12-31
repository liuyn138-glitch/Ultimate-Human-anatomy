"""Separate transport, sensor delay, finite grid, time truncation, sampling and nonlinearity."""
import numpy as np

from hh.pulse.cases import load_window
from hh.pulse.physics import ML, MMHG, require
from hh.pulse.reference import phasor
from .metrics import csv_table, digest, harmonic, tone
from .timing import Observation, unpack, forecast_record


def delayed(signal, delta_s, sample_times):
    """Instrument replay of a periodic native trace. Do not roll by rounded sample counts."""
    copy = signal.stations(sample_times)
    measured = copy.copy()
    measured[:, :, 1] = signal.stations(np.mod(sample_times-delta_s, signal.time[-1]))[:, :, 1]
    return copy, measured


def record(cfg, raw, out):
    c, r = cfg["clock"], cfg["renal"]
    n = cfg["solver"]["cells"][-1]
    native = load_window(raw, "C-pressure", n)
    true_before = digest(native.trace)
    observations = []
    for hz in c["rates_Hz"]:
        t = np.arange(hz)/hz
        for lag in c["delays_ms"]:
            true, measured = delayed(native, lag/1000, t)
            require(np.array_equal(true[:, :, [0, 2]], measured[:, :, [0, 2]]) and
                    digest(native.trace) == true_before, "changed nonlinear p, A or state")
            # Same small-signal estimator applied to the finite-amplitude simulation.
            obs = Observation(cfg, "1D", hz, 4, lag)
            compressed = obs.reduce(measured[:, 0, 1]/ML)
            free, status, cost = obs.optimize(compressed)
            fixed, status0, cost0 = obs.optimize(compressed, 0.)
            held = tone(measured[:, 0, 1]/ML, c["holdout_Hz"])
            result = dict(hz=hz, delta_ms=lag, physical_hash=digest(true), recorded_hash=digest(measured),
                          fit=status, fit_assumed_sync=status0, score=cost, score_assumed_sync=cost0,
                          estimate=unpack(free).tolist() if free is not None else None,
                          assumed_sync=unpack(fixed).tolist() if fixed is not None else None,
                          estimated_minus_device_ms=float(unpack(free)[3]-lag) if free is not None else None,
                          forecast_rel=float(abs(obs.forecast(free)/held-1)) if free is not None else None,
                          shifts={})
            for j, label in enumerate(("in", "mid", "out")):
                # Pressure ratio is with respect to known inlet, Q delay to same-channel truth.
                for k, _, _ in r["pressure_drive_mmHg"]:
                    qs, qo = tone(true[:, j, 1], k), tone(measured[:, j, 1], k)
                    p0, px = tone(true[:, 0, 0], k), tone(true[:, j, 0], k)
                    result["shifts"][f"{label}_{k}Hz"] = dict(q_instrument=harmonic(qo, qs, k),
                                                             p_transfer=harmonic(px, p0, k),
                                                             relative_qp_deg=float(np.angle(qo/px, deg=True)))
            observations.append(result)
    # Relative phase between two grids is only a proxy. Keep the reference discretization visible.
    table = []
    for name in ("C-small", "C-pressure"):
        best = load_window(raw, name, n, 4)
        best_values = best.stations()[:-1]
        for cells, div in ([(c0, 1) for c0 in cfg["solver"]["cells"]]+[(n, 2), (n, 4)]):
            w = load_window(raw, name, cells, div)
            sampled = w.stations()[:-1]
            for k, amp, phi in r["pressure_drive_mmHg"]:
                for j, location in enumerate(("in", "mid", "out")):
                    pressure_ratio, flow_ratio = phasor(w.tube, w.load, 2j*np.pi*k, j*w.tube.length/2,
                                                        given="p")
                    for m, (field, ratio) in enumerate((("p", pressure_ratio), ("Q", flow_ratio))):
                        mul = r["small_signal_multiplier"] if name == "C-small" else 1.
                        exact = amp*MMHG*mul*np.exp(1j*phi)*ratio
                        baseline = tone(best_values[:, j, m], k)
                        current = tone(sampled[:, j, m], k)
                        coarse = harmonic(current, baseline, k)
                        remaining = harmonic(baseline, exact, k)
                        combined = harmonic(current, exact, k)
                        table.append(dict(model=name, n=cells, divisor=div, station=location, field=field,
                                          Hz=k, dt_s=w.dt, relative_to_fine_ms=coarse["lag_ms"],
                                          relative_to_fine_gain=coarse["gain_ratio"],
                                          fine_minus_linear_ms=remaining["lag_ms"],
                                          net_minus_linear_ms=combined["lag_ms"],
                                          lag_composition_residual_ms=combined["lag_ms"]-coarse["lag_ms"]
                                          -remaining["lag_ms"]))
    csv_table(out/"phase-budget.csv", table)
    return dict(nonlinear_device=observations,
                full_resolution_truth_sha256=true_before,
                max_sampled_lag_error_ms=max(abs(row["delta_ms"]-s["q_instrument"]["lag_ms"])
                                             for row in observations for s in row["shifts"].values()),
                max_composition_residual_ms=max(abs(q["lag_composition_residual_ms"]) for q in table),
                max_abs_vs_fine_ms=max(abs(q["relative_to_fine_ms"]) for q in table),
                max_abs_refined_time_ms=max(abs(q["relative_to_fine_ms"]) for q in table if q["n"] == n))
