"""Registered simulation matrix and waveforms. No reference values enter the integrator."""
from dataclasses import asdict, replace
import json
from pathlib import Path
import time

import numpy as np

from .boileau import tables, inflow
from .physics import Load, MMHG, ML, protocol, tube_from, renal_load
from .solver import Window, initial, sinusoids, solve, periodic, sampled_balance


def gaussian(peak, center, width):
    if not (peak > 0 and width > 0 and center > 0):
        raise ValueError("invalid pulse")
    return lambda t: peak*np.exp(-((t-center)/width)**2)


def matrix(cfg):
    """(scenario, cells, temporal divisor). Finer jobs first within each series."""
    def sequence(grids):
        return ([(grids[-1], r) for r in reversed(cfg["solver"]["dt_divisors"])] +
                [(n, 1) for n in grids[:-1]])
    base = cfg["solver"]["cells"]
    items = []
    for n, r in sequence(base):
        items.extend([(name, n, r) for name in ("B", "C-pressure", "C-small")])
    for n, r in sequence(cfg["pulse"]["cells"]):
        items.extend([(name, n, r) for name in ("A-dry", "A-wet")])
    for name in ("C-raw", "C-match", "C-smaller", "B-no-origin"):
        items.append((name, base[-1], 1))
    for i in range(len(cfg["renal"]["reflection_factors"])):
        items.append(("echo-"+str(i), base[-1], 1))
    for i in range(len(cfg["lab"]["reflected_Rp_factors"])):
        items.append(("lab-"+str(i), cfg["lab"]["spatial_cells"], 1))
    return items


def scenario(name, n, divisor, data, cfg):
    """Yield a native trace and full-cycle closure records. x increases from inlet to outlet."""
    if name in ("A-dry", "A-wet"):
        a = cfg["pulse"]
        tube = tube_from(a, viscosity=a["mu_Pa_s"][int(name == "A-wet")])
        load = Load("absorb")
        f = gaussian(a["peak_m3_s"], a["peak_s"], a["gamma_per_s2"]**-.5)
        w = solve(tube, load, "q", f, initial(tube, load, n), a["until_s"], a["design_speed"],
                  divisor=divisor, snapshots=a["snapshot_s"], cfg=cfg["solver"])
        return w, [w.diagnostics], {}
    if name in ("B", "B-no-origin"):
        b = cfg["carotid"]
        tube = tube_from(b)
        load = Load("rcr", b["Rp_SI"], b["Rd_SI"], b["C_SI"], b["pv_Pa"])
        drive = inflow(b, tables(data, 2)["inflow"], negative=name != "B")
        return periodic(tube, load, "q", drive, initial(tube, load, n, pressure_pa=0.),
                        b["period_s"], b["design_speed"], divisor=divisor,
                        minimum=b["reported_cycle"], retain=[b["reported_cycle"]], cfg=cfg["solver"])
    r = cfg["renal"]
    tube = tube_from(r)
    load = renal_load(r, tube, match=name != "C-raw")
    if name.startswith("echo-") or name.startswith("lab-"):
        i = int(name.split("-")[1])
        tube = replace(tube, viscosity=0.)
        if name.startswith("echo-"):
            load = Load("resistor", tube.zc*r["reflection_factors"][i], pv=tube.pref)
            drive = gaussian(1e-8, r["isolated_pulse_peak_s"], r["isolated_pulse_width_s"])
            duration, snapshots = r["isolated_pulse_end_s"], ()
        else:
            lab = cfg["lab"]
            load = replace(load, rp=tube.zc*lab["reflected_Rp_factors"][i], pv=tube.pref)
            drive = gaussian(lab["gaussian_peak_ml_s"]*ML, lab["gaussian_peak_s"], lab["gaussian_width_s"])
            duration = lab["pulse_separation_ms"]*.001
            snapshots = np.linspace(0, duration, lab["samples"])
        w = solve(tube, load, "q", drive, initial(tube, load, n), duration, r["design_speed"],
                  divisor=divisor, snapshots=snapshots, cfg=cfg["solver"])
        return w, [w.diagnostics], {}
    if name not in ("C-raw", "C-match", "C-pressure", "C-small", "C-smaller"):
        raise ValueError("unregistered case")
    small = name in ("C-small", "C-smaller")
    if small:
        load = replace(load, pv=tube.pref)
    mean_q = 0. if small else r["mean_q_ml_s"]*ML
    if name in ("C-raw", "C-match"):
        drive = sinusoids(mean_q, [(k, a*ML, phase) for k, a, phase in r["flow_drive_ml_s"]])
        inlet = "q"
    else:
        s = r["small_signal_multiplier"] if small else 1.
        if name == "C-smaller":
            s /= 10
        drive = sinusoids(tube.pref, [(k, a*MMHG*s, phase) for k, a, phase in r["pressure_drive_mmHg"]])
        inlet = "p"
    start = initial(tube, load, n, q=mean_q, pc=load.pv+load.rd*mean_q)
    return periodic(tube, load, inlet, drive, start, r["period_s"], r["design_speed"],
                    minimum=9 if small else 2, divisor=divisor, cfg=cfg["solver"])


def case_key(name, n, divisor):
    return f"{name}-{n}-t{divisor}"


def record(job, data, output):
    tic = time.perf_counter()
    cfg = protocol()
    key = case_key(*job)
    info = dict(key=key, scenario=job[0], cells=job[1], step_divisor=job[2])
    dest = Path(output)/key
    dest.mkdir()
    try:
        w, history, saved = scenario(*job, data, cfg)
        w.save(dest/"trace.npz")
        for k, sample in saved.items():
            if sample is not w:
                sample.save(dest/f"cycle-{k}.npz")
        info.update(status="computed", tube=asdict(w.tube), load=asdict(w.load),
                    samples=[sampled_balance(w.trace, w.dt, w.load.cap, w.load.pv, m) for m in (240, 1200, 4800)],
                    diagnostics=w.diagnostics, history=history)
    except Exception as exc:
        info.update(status="FAIL", error=type(exc).__name__, reason=str(exc), detail=getattr(exc, "detail", {}))
    info["elapsed_s"] = time.perf_counter()-tic
    write(dest/"record.json", info)
    return key, info["status"], info["elapsed_s"], info.get("reason")


def write(path, value):
    with Path(path).open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False)
        stream.write("\n")


def read(path):
    return json.loads(Path(path).read_text("utf-8"))


def load_window(directory, name, cells, divisor=1, cycle=None):
    from .physics import Tube
    dest = Path(directory)/case_key(name, cells, divisor)
    d = read(dest/"record.json")
    if d["status"] != "computed":
        raise ValueError("no valid window "+d["key"])
    f = "trace.npz"
    row = d["diagnostics"]
    if cycle is not None and cycle != row["cycle"]:
        f = f"cycle-{cycle}.npz"
        row = d["history"][cycle-1]
    with np.load(dest/f, allow_pickle=False) as v:
        return Window(Tube(**d["tube"]), Load(**d["load"]), v["state"], float(v["pc_Pa"]),
                      v["trace"], float(v["dt_s"]), v["receipts"], v["frames"], v["indices"], row)
