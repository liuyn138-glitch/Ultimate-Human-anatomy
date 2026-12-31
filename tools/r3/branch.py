"""A separate synthetic renal branch. Fixed-flow and fixed-pressure comparisons are distinct."""
from dataclasses import asdict, replace
import math

import numpy as np

from hh import renal
from hh.pulse.cases import load_window, case_key
from hh.pulse.physics import Load, MMHG, ML, tube_from, renal_load, convert
from hh.pulse.reference import phasor, reflection, z_load
from .metrics import (comparison_grid, csv_table, differences, harmonic, labeled_trace, order, peak,
                      relative, rms, tone, waveform)


def legacy(cfg):
    r = cfg["renal"]
    bed = renal.Bed(r["Rp"], r["Rd"], r["C"])
    table = []
    for n in (60, 120, 240, 480):
        rows, stats = renal.cycle(bed, n=n, mean=r["pd_mmHg"]-r["pv_mmHg"], pv=r["pv_mmHg"])
        t = np.arange(n)/n
        q = np.roll([row["qin_ml_s"] for row in rows], 1)
        z = z_load(2j*np.pi, bed.rp, bed.rd, bed.c)
        exact = r["mean_q_ml_s"]+np.imag(15*np.exp(2j*np.pi*t)/z)
        zd = z_load((1-np.exp(-2j*np.pi/n))*n, bed.rp, bed.rd, bed.c)
        table.append(dict(n=n, full_signal_ml_s=waveform(t, q, exact), **stats,
                          discrete_response_error_ml_s=abs(tone(q)-15/zd)))
    return table


def zero_d(w, t, *, pressure_input):
    """Continuous RCR with the same harmonic amplitudes. No extra tube drop."""
    r = w["renal"]
    base = np.full_like(t, float(r["pd_mmHg"]))
    q = np.full_like(t, float(r["mean_q_ml_s"]))
    for k, amp, phase in r["pressure_drive_mmHg" if pressure_input else "flow_drive_ml_s"]:
        z = z_load(2j*np.pi*k, r["Rp"], r["Rd"], r["C"])
        incident = amp*np.exp(1j*(2*np.pi*k*t+phase))
        base += np.imag(incident if pressure_input else z*incident)
        q += np.imag(incident/z if pressure_input else incident)
    return np.column_stack((base*MMHG, q*ML))


def limits(cfg):
    r = cfg["renal"]
    t = tube_from(r)
    raw = renal_load(r, t)
    s = 1j*2*np.pi
    table = []
    for scale in (1., .1, .01, .001, 1e-6, 1e-9):
        z = phasor(replace(t, length=scale*t.length), raw, s, 0.)[0]
        low = phasor(t, raw, scale*s, 0.)[0]
        table.append(dict(scale=scale, length_m=scale*t.length, z_length_Pa_s_m3=[z.real, z.imag],
                          length_rel=abs(z/z_load(s, raw.rp, raw.rd, raw.cap)-1),
                          frequency_Hz=scale, z_low_Pa_s_m3=[low.real, low.imag],
                          freq_rel=abs(low/(raw.rp+raw.rd+t.resistance)-1),
                          freq_vs_original_rel=abs(low/(raw.rp+raw.rd)-1)))
    return table


def decision(cfg, out):
    r, d = cfg["renal"], cfg["decision"]
    records, counts = [], {}
    for length in d["lengths_mm"]:
        t = replace(tube_from(r), length=length*.001)
        for rp in d["Rp"]:
            lump = Load.lab_units(rp, r["Rd"], r["C"], r["pd_mmHg"])
            corrected = replace(lump, rp=lump.rp-t.resistance)
            for f in d["frequencies_Hz"]:
                s = 2j*np.pi*f
                z0 = z_load(s, lump.rp, lump.rd, lump.cap)
                for pos in d["fraction_x"]:
                    p, q = phasor(t, corrected, s, pos*t.length)
                    for field, z1, reference in (("p", p, z0), ("q", q, 1.)):
                        e = harmonic(reference, z1, f)
                        delta = abs(e["phase_deg"])
                        gain = abs(e["gain_ratio"]-1)
                        amp_ok = gain <= d["gain_relative"]
                        for lag in d["delay_uncertainty_ms"]:
                            bound = 360*f*lag/1000
                            if not amp_ok or delta-bound > d["phase_deg"]:
                                choice = "1D"
                            elif delta+bound <= d["phase_deg"]:
                                choice = "0D"
                            else:
                                choice = "ambiguous"
                            key = (lag, field, choice)
                            counts[key] = counts.get(key, 0)+1
                            records.append(dict(L_mm=length, rp_old=rp, rp_matched=corrected.rp*ML/MMHG,
                                                f_Hz=f, x_over_L=pos, output=field, lag_bound_ms=lag,
                                                absolute_gain_1D_SI=abs(z1), absolute_gain_0D_SI=abs(reference),
                                                gain_ratio_0D_over_1D=e["gain_ratio"],
                                                phase_0D_minus_1D_deg=e["phase_deg"],
                                                phase_uncertainty_deg=bound, decision=choice))
    csv_table(out/"decision.csv", records)
    return [dict(lag_bound_ms=key[0], field=key[1], choice=key[2], rows=n) for key, n in sorted(counts.items())]


def echo(cfg, raw):
    r = cfg["renal"]
    n = cfg["solver"]["cells"][-1]
    results = []
    for i, k in enumerate(r["reflection_factors"]):
        w = load_window(raw, f"echo-{i}", n)
        y = w.stations()[:, 1, 0]-w.tube.pref
        arrival = r["isolated_pulse_peak_s"]+.5*w.tube.length/w.tube.cd
        returning = arrival+w.tube.length/w.tube.cd
        left = abs(w.time-arrival) < .005
        right = abs(w.time-returning) < .005
        _, incident = peak(w.time[left], y[left])
        time, magnitude = peak(w.time[right], abs(y[right]))
        observed = math.copysign(magnitude, y[right][np.argmax(abs(y[right]))])/incident
        expected = reflection(w.load.rp, w.tube.zc)
        results.append(dict(resistance_over_zc=k, incident_Pa=incident, reflection_s=time,
                            observed=observed, predicted=expected, abs_error=abs(observed-expected),
                            passed=abs(observed-expected) < .01))
    return results


def linear_comparison(w, cfg, scale):
    r = cfg["renal"]
    signals = w.stations()[:-1]
    sines = r["pressure_drive_mmHg"]
    t = w.time[:-1]
    coeffs = []
    scores = {}
    for j, label in enumerate(("in", "mid", "out")):
        h = w.tube.length*j/2
        linear = np.zeros((len(t), 2))
        linear[:, 0] = w.tube.pref
        for k, amp, phi in sines:
            s = 2j*np.pi*k
            target = phasor(w.tube, w.load, s, h, given="p")
            for channel, key in enumerate(("p", "q")):
                fundamental = target[channel]*(amp*MMHG*scale*np.exp(1j*phi))
                linear[:, channel] += np.imag(fundamental*np.exp(s*t))
                observed = tone(signals[:, j, channel], k)
                e = harmonic(observed, fundamental, k)
                coeffs.append(dict(station=label, field=key, Hz=k, expected_abs=abs(fundamental),
                                   observed_abs=abs(observed), **e))
        for channel, key in enumerate(("p", "q")):
            scores[label+"_"+key] = waveform(t, signals[:, j, channel], linear[:, channel])
    max_gain = max(abs(1-e["gain_ratio"]) for e in coeffs)
    max_phase = max(abs(e["phase_deg"]) for e in coeffs)
    return dict(harmonics=coeffs, max_gain_error=max_gain, max_phase_deg=max_phase, waveforms=scores,
                passed=max_gain < r["small_gain_error"] and max_phase < r["small_phase_deg"])


def nonlinear(cfg, raw, out):
    r = cfg["renal"]
    n = cfg["solver"]["cells"][-1]
    t = np.arange(r["samples"])/r["samples"]
    report = {}
    for name in ("C-raw", "C-match", "C-pressure"):
        w = load_window(raw, name, n)
        pressure_input = name == "C-pressure"
        fields = w.stations(t)
        zero = zero_d(cfg, t, pressure_input=pressure_input)
        samples = list(labeled_trace(t, fields))
        for row, ref in zip(samples, zero, strict=True):
            row["zero_p_Pa"], row["zero_Q_m3_s"] = ref
        csv_table(out/(name+".csv"), samples)
        errors = {}
        for j, label in enumerate(("in", "mid", "out")):
            for channel, key in enumerate(("p", "q")):
                a, b = fields[:, j, channel], zero[:, channel]
                err = abs(float(b.mean()/a.mean()-1))
                errors[label+"_"+key] = dict(one_mean_SI=float(a.mean()), zero_mean_SI=float(b.mean()),
                                             mean_error=err, mean_pass=err <= cfg["decision"]["mean_relative"],
                                             zero_vs_one=waveform(t, b, a),
                                             harmonics={str(k): harmonic(tone(b, k), tone(a, k), k)
                                                        for k in (1, 2, 7)})
        report[name] = dict(metrics=errors, mean_inlet_mmHg=float(fields[:, 0, 0].mean()/MMHG),
                            mean_inlet_ml_s=float(fields[:, 0, 1].mean()/ML),
                            mean_outlet_ml_s=float(fields[:, 2, 1].mean()/ML),
                            mean_drop_mmHg=float((fields[:, 0, 0]-fields[:, 2, 0]).mean()/MMHG))
    return report


def study_c(cfg, raw, out):
    r = cfg["renal"]
    tube = tube_from(r)
    raw_load = renal_load(r, tube)
    fixed = renal_load(r, tube, match=True)
    units = dict(original={k: r[k] for k in ("Rp", "Rd", "C", "pd_mmHg", "pv_mmHg", "mean_q_ml_s")},
                 original_SI=asdict(raw_load), matched_SI=asdict(fixed),
                 matched_Rp=convert(fixed.rp, "mmHg s/mL", from_si=True),
                 linear_pipe_R=tube.resistance*ML/MMHG, steady_pipe_R=(raw_load.rp-fixed.rp)*ML/MMHG,
                 Zc=tube.zc*ML/MMHG, tube_SI=asdict(tube), Ad_m2=tube.ad, Ad_mm2=tube.ad*1e6,
                 cd_m_s=tube.cd, time_constant_s=raw_load.rd*raw_load.cap,
                 inlet_pressure_Pa=tube.pref, mean_flow_m3_s=r["mean_q_ml_s"]*ML)
    grids = cfg["solver"]["cells"]
    summaries, small, trajectories = {}, [], []
    for name in ("C-pressure", "C-small"):
        windows = {}
        for n, div in comparison_grid(cfg, name):
            w = windows[n, div] = load_window(raw, name, n, div)
            if name == "C-small":
                row = linear_comparison(w, cfg, r["small_signal_multiplier"])
                small.append(dict(key=case_key(name, n, div), cells=n, divisor=div, **row))
        summaries[name] = differences(windows, grids)
        if name == "C-pressure":
            # Self-reference explicitly labelled. Shared input pressure is a constraint.
            t = np.arange(1200)/1200.
            exact = windows[grids[-1], 4].stations(t)
            for (n, div), w in windows.items():
                s = w.stations(t)
                trajectories.append(dict(cells=n, divisor=div,
                                         vs_fine={f"{label}_{key}": waveform(t, s[:, j, k], exact[:, j, k])
                                                  for j, label in enumerate(("in", "mid", "out"))
                                                  for k, key in enumerate(("p", "q"))}))
    smaller = load_window(raw, "C-smaller", grids[-1])
    return dict(units=units, limits=limits(cfg), echoes=echo(cfg, raw),
                small=small, smaller=linear_comparison(smaller, cfg, r["small_signal_multiplier"]/10),
                old_BE=legacy(cfg), nonlinear=nonlinear(cfg, raw, out), decision=decision(cfg, out),
                self_differences=summaries, pressure_refinement=trajectories)
