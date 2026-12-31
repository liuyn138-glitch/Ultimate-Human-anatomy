"""Blind use of the case A/B inputs and the registered times. No reference fitting."""
import math

import numpy as np

from hh.pulse.boileau import tables, SCHEMES
from hh.pulse.cases import load_window, gaussian, case_key
from hh.pulse.physics import tube_from, Load, require
from hh.pulse.reference import phasor, simple_wave, viscous_envelope
from hh.pulse.solver import pressure
from .metrics import (carotid_columns, comparison_grid, csv_table, differences, labeled_trace,
                      order, peak, published_errors, relative, waveform)


def laplace(a, tube, *, duration=4., rate=8000, shift=6.):
    """Bromwich quadrature on an equispaced frequency grid. exp(-s t) transform."""
    n = int(duration*rate)
    t = np.arange(int(rate*a["until_s"])+1)/rate
    s = shift+2j*np.pi*np.fft.rfftfreq(n, 1/rate)
    g = a["gamma_per_s2"]
    q = a["peak_m3_s"]*math.sqrt(np.pi/g)*np.exp(-s*a["peak_s"]+s*s/(4*g))
    fields = np.zeros((len(t), 3, 2))
    for j, x in enumerate((0., tube.length/2, tube.length)):
        h = np.array([phasor(tube, Load("absorb"), z, x) for z in s])
        for k in range(2):
            values = np.fft.irfft(q*h[:, k], n=n)
            fields[:, j, k] = values[:len(t)]*rate*np.exp(shift*t)
    return t, fields


def table_a(window, a, tab, times, wet):
    rows = []
    for scheme in SCHEMES:
        sample = tab[scheme+("_viscous" if wet else "_inviscid")]
        x = sample[:, 0]
        y = pressure(window.tube, window.profiles(times, x)[:, :, 0])/1000
        for j, t in enumerate(times):
            values, ref = y[j], sample[:, j+1]
            rows.append(dict(case="viscous" if wet else "inviscid", scheme=scheme, t_s=t,
                             distance_samples=len(sample), repeated_x=int(np.sum(np.diff(x) == 0)),
                             peak_kPa=float(values.max()), reference_peak_kPa=float(ref.max()),
                             peak_x_m=float(x[np.argmax(values)]), reference_peak_x_m=float(x[np.argmax(ref)]),
                             **relative(values, ref)))
    return rows


def pulse_benchmark(cfg, raw, data, out):
    a = cfg["pulse"]
    tab = tables(data, 1)
    result, comparisons, spatial = {}, [], []
    times = a["snapshot_s"]
    pulse = gaussian(a["peak_m3_s"], a["peak_s"], a["gamma_per_s2"]**-.5)
    for wet, name in enumerate(("A-dry", "A-wet")):
        tube = tube_from(a, viscosity=a["mu_Pa_s"][wet])
        t, analytic = laplace(a, tube)
        _, alt = laplace(a, tube, duration=6., shift=5., rate=16000)
        checks = {"alternate_inversion_max_abs_SI": abs(analytic-alt[::2]).max(axis=(0, 1)).tolist()}
        if not wet:
            exact = np.stack([pulse(t-x/tube.cd) for x in (0., tube.length/2, tube.length)], axis=1)
            checks["closed_delay_max_abs_SI"] = [float(np.max(abs(analytic[:, :, 0]-tube.zc*exact))),
                                                  float(np.max(abs(analytic[:, :, 1]-exact)))]
            analytic = np.stack((tube.zc*exact, exact), axis=-1)
            nonlinear = np.array([[simple_wave(tube, pulse, u, x) for x in
                                   (0., tube.length/2, tube.length)] for u in t])
        windows, rows = {}, []
        for n, div in comparison_grid(cfg, name):
            w = windows[n, div] = load_window(raw, name, n, div)
            signals = w.stations(t)
            native = w.stations()
            ti, pi = peak(w.time, native[:, 0, 0])
            to, po = peak(w.time, native[:, 2, 0])
            f = abs(native[:, 1, 0]+tube.zc*native[:, 1, 1])
            b = abs(native[:, 1, 0]-tube.zc*native[:, 1, 1])
            peaks, envelope = [], []
            cell_x = (np.arange(n)+.5)*tube.length/n
            for ts, profile in zip(times, w.profiles(times, cell_x), strict=True):
                xloc, height = peak(cell_x, pressure(tube, profile[:, 0]))
                expected = tube.zc*a["peak_m3_s"]*viscous_envelope(tube, xloc)
                peaks.append(dict(t_s=ts, x_m=xloc, height_Pa=height, asymptote_Pa=expected,
                                  peak_error_relative=height/expected-1))
                envelope.append(height/expected)
            row = dict(key=case_key(name, n, div), cells=n, divisor=div, steps=w.diagnostics["steps"],
                       dt_s=w.dt, travel_s=to-ti, travel_error_relative=(to-ti)*tube.cd/tube.length-1,
                       observed_speed_m_s=tube.length/(to-ti), incident_peak_Pa=pi, outlet_peak_Pa=po,
                       signed_loss=1-po/pi, ratio_backward_forward=float(b.max()/f.max()),
                       outlet_vs_envelope=po/(tube.zc*a["peak_m3_s"]*viscous_envelope(tube, tube.length))-1,
                       snapshot_max_relative_to_envelope=float(abs(np.asarray(envelope)-1).max()),
                       snapshot_peaks=peaks,
                       signals={label+"_"+field: waveform(t, signals[:, j, k], analytic[:, j, k], closed=True)
                                for j, label in enumerate(("in", "mid", "out"))
                                for k, field in enumerate(("p", "q"))})
            if not wet:
                row["nonlinear_outlet"] = {key: waveform(t, signals[:, 2, k], nonlinear[:, 2, k], closed=True)
                                            for k, key in enumerate(("p", "q"))}
                if div == 1 and rows:
                    row["order_nonlinear_p"] = order(rows[-1]["nonlinear_outlet"]["p"]["rms_ac_relative"],
                                                     row["nonlinear_outlet"]["p"]["rms_ac_relative"])
            if div == 1 and rows:
                row["order_linear_p"] = order(rows[-1]["signals"]["out_p"]["rms_ac_relative"],
                                              row["signals"]["out_p"]["rms_ac_relative"])
            rows.append(row)
        w = windows[a["cells"][-1], 1]
        main = rows[len(a["cells"])-1]
        if wet:
            checks["viscous_asymptote"] = abs(main["outlet_vs_envelope"]) < a["viscous_peak_vs_asymptote"]
        else:
            checks["transit"] = abs(main["travel_error_relative"]) < a["arrival_rel"]
            checks["spurious_reflection"] = main["ratio_backward_forward"] < a["reflection_ratio"]
            checks["peak_loss_paper"] = abs(main["signed_loss"]) < a["amplitude_loss_paper"]
        result[name] = dict(theory_c_m_s=tube.cd, checks=checks, matrix=rows,
                            self_differences=differences(windows, a["cells"]))
        comparisons.extend(table_a(w, a, tab, times, wet))
        x = np.linspace(0, tube.length, 1001)
        snapshots = pressure(tube, w.profiles(times, x)[:, :, 0])
        for i, position in enumerate(x):
            spatial.append(dict(scenario=name, x_m=position, **{f"p_{ts}s_Pa": values[i] for ts, values in
                                                               zip(times, snapshots, strict=True)}))
        csv_table(out/(name+".csv"), list(labeled_trace(t[::8], w.stations(t[::8]))))
    csv_table(out/"A-snapshots.csv", spatial)
    csv_table(out/"A-external.csv", comparisons)
    return result


def b_comparison(cfg, raw, data, out):
    b = cfg["carotid"]
    table = tables(data, 2)
    t, ref = table["3D"][:, 0], table["3D"][:, 1:]
    origins = {}
    # This diagnostic only interprets the archived methods' phase convention.
    # It is never applied to our primary solver output.
    shift = round(1000*b["add_s"])
    for s in SCHEMES:
        x = table[s][:, 1:]
        origins[s] = dict(raw_times=published_errors(x, ref), file_peak_flow_ms=int(x[:, 1].argmax()),
                          diagnostic_plus_55ms=published_errors(np.roll(x, -shift, axis=0), ref))
    windows, matrix = {}, []
    for n, div in comparison_grid(cfg, "B"):
        w = windows[n, div] = load_window(raw, "B", n, div, b["reported_cycle"])
        local = carotid_columns(w.stations(t), w.tube)
        errors = published_errors(local, ref)
        matrix.append(dict(cells=n, divisor=div, steps=w.diagnostics["steps"], dt_s=w.dt,
                           cycle=w.diagnostics["cycle"], closure=w.diagnostics["closure"],
                           paper=errors, metrics={k: waveform(t, v, truth) for k, v, truth in
                           zip(("p", "q", "dr", "dp"), local.T, ref.T, strict=True)}))
    n = cfg["solver"]["cells"][-1]
    primary = windows[n, 1]
    terminal = load_window(raw, "B", n)
    wrong = load_window(raw, "B-no-origin", n, cycle=b["reported_cycle"])
    a, end, negative = [carotid_columns(w.stations(t), w.tube) for w in (primary, terminal, wrong)]
    metric = published_errors(a, ref)
    checks = {key: {f: metric[f]["RMS"] < limit for f, limit in b[key].items()}
              for key in ("local_RMS_percent", "printed_summary_percent")}
    csv_table(out/"B.csv", list(labeled_trace(t, primary.stations(t))))
    comparison = []
    for i, t0 in enumerate(t):
        values = {}
        for j, key in enumerate(("p_kPa", "Q_mL_s", "dr_mm", "dp_kPa")):
            for label, y in (("3D", ref), ("1D", a), ("wrong_origin", negative)):
                values[label+"_"+key] = y[i, j]
        comparison.append(dict(t_s=t0, **values))
    csv_table(out/"B-vs-published.csv", comparison)
    return dict(samples=len(t), reference_peak_flow_ms=int(ref[:, 1].argmax()), archived=origins,
                radius_m=primary.tube.radius, area_zero_cm2=primary.tube.area(0.)*1e4,
                area_d_cm2=primary.tube.ad*1e4, c_d_m_s=primary.tube.cd,
                c_at_mean_p_m_s=primary.tube.speed(primary.tube.area(float(a[:, 0].mean()*1000))),
                matrix=matrix, self_differences=differences(windows, cfg["solver"]["cells"]),
                primary=metric, checks=checks, final_cycle=terminal.diagnostics["cycle"],
                converged=published_errors(end, ref), wrong_origin=published_errors(negative, ref))
