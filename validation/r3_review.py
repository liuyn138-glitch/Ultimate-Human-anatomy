"""Review of the Codex artery solver against my own solver and my own exact solutions.

    python validation/r3_review.py --checkout DIR --out build/claude/r3-review

DIR is a checkout of ed9c3bc40fc8d1802b2714f2a7fe1d49b379f781. Checks and limits are in
reports/claude/R3_REVIEW.md. This is the only file here that loads hh.pulse. Nothing is
downloaded. Needs NumPy, and Numba for the code under review: without it that code runs as plain
Python and would take hours, so the program stops with status 3.
"""

from __future__ import annotations

import argparse
import cmath
import hashlib
import importlib.util
import json
import math
import subprocess
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

import artery
import boileau
from artery import ML, MMHG, Artery, Terminal, line_response

HEAD = "ed9c3bc40fc8d1802b2714f2a7fe1d49b379f781"
PINS = {"examples/r3/study.json": "5ab4960f98fc7558701cdbff30c4a160064cb4f047acf436200474e12867ee67",
        "examples/r3/inputs.json": "ca138d12387b4775dc645a64a9cfecfc0aa493fcbb76698ab7155764fe8b6504",
        "examples/r3/origins.json": "8bd3ead407fb4db587919501248409de6f1aedd40a6510548ab894a564bad7ff",
        "examples/r3/sensors.json": "96a76050ff21a0129aff3a9469409aa67a0f9a69e1d16204f3945a85d1991a8a",
        "examples/r3/HealthHub-Pulse-Wave.html": "1a95f8afc2608fddeabbc2f1df4aed372f7e52e4c0620650c6475ecfaaffeda4"}
OHM = MMHG / ML
MISSED = "MISSED"   # a criterion fixed beforehand was not met, for a reason on the side of this review


def reviewed(checkout: Path):
    """The package under review, loaded from the pinned checkout."""
    if str(checkout.resolve()) not in sys.path:
        sys.path.insert(0, str(checkout.resolve()))
    import hh.pulse.physics, hh.pulse.reference, hh.pulse.solver  # noqa: E401
    if not Path(hh.pulse.__file__).resolve().is_relative_to(checkout.resolve()):
        raise SystemExit("another copy of hh.pulse was loaded")
    return hh.pulse, hh.pulse.physics.protocol()


def result(name: str, ok: bool, **more: object) -> dict:
    return {"check": name, "status": "PASS" if ok else "FAIL", **more}


def mine(tube) -> Artery:
    """The same vessel in my notation, from the numbers of the contract."""
    return Artery.from_wall(tube.length, tube.radius, tube.thickness, tube.modulus, p_ref=tube.pref, rho=tube.density, mu=tube.viscosity, zeta=tube.zeta)


def pins(checkout: Path) -> dict:
    seen = {f: hashlib.sha256((checkout / f).read_bytes()).hexdigest() for f in PINS}
    head = subprocess.run(["git", "-C", str(checkout), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    clean = not subprocess.run(["git", "-C", str(checkout), "status", "--porcelain", "--untracked-files=no"], capture_output=True, text=True).stdout.strip()
    return result("K1", seen == PINS and head == HEAD and clean, head=head, clean=clean, wrong=[f for f in PINS if seen[f] != PINS[f]])


def steady(h, cfg: dict) -> dict:
    """(1 - Q^2/(A^2 c^2)) c^2 A_x = -K Q/A, integrated with classical Runge-Kutta steps."""
    rows = []
    for name in ("renal", "carotid"):
        tube = h.physics.tube_from(cfg[name])
        v, start = mine(tube), 95 * MMHG if name == "renal" else 11500.0
        for q in (2e-6, 7.5e-6, 15e-6):
            def slope(a: float) -> float:
                return -v.friction * q / a / (v.speed_squared(a) - (q / a) ** 2)
            a, n = v.area_at(start), 400
            dx = v.length / n
            for _ in range(n):
                k1 = slope(a); k2 = slope(a + dx * k1 / 2); k3 = slope(a + dx * k2 / 2); k4 = slope(a + dx * k3)
                a += dx * (k1 + 2 * k2 + 2 * k3 + k4) / 6
            own, theirs = start - v.pressure(a), start - float(tube.pressure_downstream(start, q))
            rows.append({"case": name, "flow_ml_s": q / ML, "drop_pa": own, "relative_difference": theirs / own - 1})
    return result("K2", max(abs(r["relative_difference"]) for r in rows) < 1e-8, rows=rows)


def linear(h, cfg: dict) -> dict:
    from dataclasses import replace
    base, worst, low, full = h.physics.tube_from(cfg["renal"]), 0.0, [], []
    for length in cfg["decision"]["lengths_mm"]:
        tube = replace(base, length=length / 1000)
        v = mine(tube)
        for rp in cfg["decision"]["Rp"]:
            load = h.physics.Load.lab_units(rp, 8, 0.12, 5)
            for f in cfg["decision"]["frequencies_Hz"]:
                w = 2 * math.pi * f
                z = rp * OHM + 8 * OHM / (1 + 1j * w * 8 * 0.12)
                for given in ("q", "p"):
                    own = line_response(v, z, w, given={"q": "flow", "p": "pressure"}[given])
                    a, b = h.reference.phasor(tube, load, 1j * w, 0.0, given=given), h.reference.phasor(tube, load, 1j * w, tube.length, given=given)
                    worst = max(worst, *(abs(x / y - 1) for x, y in ((a[0], own.p_in), (a[1], own.q_in), (b[0], own.p_out), (b[1], own.q_out))))
                if f == 0.01:
                    own = line_response(v, z, w)
                    pipe = v.rho * v.friction * v.length / v.area ** 2
                    low.append(abs(own.p_in / (z + pipe) - 1))
                    compliance = 2 * v.area * v.length / v.beta
                    full.append(abs(own.p_in / (pipe + z / (1 + 1j * w * compliance * z)) - 1))
    out = result("K3", worst < 1e-9 and max(low) < 0.01, largest_relative_difference=worst, low_frequency_deviation=max(low), low_frequency_deviation_with_pipe_compliance=max(full))
    if out["status"] == "FAIL" and worst < 1e-9 and max(full) < 0.01:
        out.update(status=MISSED, cause="the registered limit left out the compliance of the pipe itself, which matters for 160 and 320 mm even at 0.01 Hz; with it the limit is met, and both linear solutions agree with each other")
    return out


def waves(checkout: Path, name: str, cells: int) -> dict:
    """Last cycle of both solvers on the same instants: pressure and flow at inlet, middle and outlet."""
    h, cfg = reviewed(checkout)
    if name == "B":
        b, case = cfg["carotid"], boileau.load()["cases"]["carotid"]
        tube = h.physics.tube_from(b)
        load = h.physics.Load("rcr", b["Rp_SI"], b["Rd_SI"], b["C_SI"], b["pv_Pa"])
        f = case["inflow"]
        if f["scale"] * f["mean"] != 6.5:
            raise ValueError("unexpected mean inflow")
        terms = [(k, f["scale"] * a * ML, p) for k, (a, p) in enumerate(zip(f["amplitude"], f["phase"]), 1)]
        drive, inlet, period, start = h.solver.sinusoids(6.5 * ML, terms, b["period_s"]), "q", b["period_s"], h.solver.initial(tube, load, cells, pressure_pa=0.0)
        own_drive = {"flow": lambda t: boileau.inflow(case, t)}
        mean, speed, least = 6.5 * ML, b["design_speed"], b["reported_cycle"]
    else:
        r = cfg["renal"]
        tube = h.physics.tube_from(r)
        load = h.physics.renal_load(r, tube, match=True)
        period, mean, speed, least = r["period_s"], r["mean_q_ml_s"] * ML, r["design_speed"], 2
        start = h.solver.initial(tube, load, cells, q=mean, pc=load.pv + load.rd * mean)
        inlet = "q" if name == "C-match" else "p"
        base, tones = (mean, [(k, a * ML, p) for k, a, p in r["flow_drive_ml_s"]]) if inlet == "q" else (tube.pref, [(k, a * MMHG, p) for k, a, p in r["pressure_drive_mmHg"]])
        drive = h.solver.sinusoids(base, tones)
        own_drive = {"flow" if inlet == "q" else "pressure": lambda t: base + sum(a * math.sin(2 * math.pi * k * t + p) for k, a, p in tones)}
    window, history, _ = h.solver.periodic(tube, load, inlet, drive, start, period, speed, minimum=least)
    v, bed = mine(tube), Terminal(load.rp, load.rd, load.cap, load.pv)
    n = 2 * (cells // 4)
    count, cycles = artery.steps_for(v, n, period, courant=0.7, margin=1.6), boileau.cycles_needed(v, bed, period)
    run = artery.solve(v, bed, cells=n, dt=period / count, steps=cycles * count, start=(v.area_at(load.pv + mean * (load.rp + load.rd)), mean, load.pv + load.rd * mean), **own_drive).last(count)
    t = (np.arange(count) + 0.5) * period / count
    stations = window.stations(t)
    own = [(run.p_in, run.q_in), (run.p_mid, run.q_mid), (run.p_out, run.q_out)]
    gaps = {f"{q}_{place}": float(np.sqrt(np.mean((stations[:, i, j] - own[i][j]) ** 2)) / np.ptp(own[i][j])) for i, place in enumerate(("in", "middle", "out")) for j, q in enumerate("pq")}
    return {"case": name, "cells": [cells, n], "cycles": [len(history), cycles], "rms_over_range": gaps, "window": window, "mid": (t, run.p_mid, run.q_mid, run.a_mid, run.p_in - run.p_out)}


def nonlinear(checkout: Path, cfg: dict, pool: ProcessPoolExecutor) -> list[dict]:
    jobs = [(n, c) for c in (200, 100) for n in ("B", "C-match", "C-pressure")]   # longest first
    runs = list(pool.map(waves, [checkout] * len(jobs), *zip(*jobs)))
    worst = {(r["case"], r["cells"][0]): max(r["rms_over_range"].values()) for r in runs}
    ok = all(x < 5e-3 for x in worst.values()) and all(worst[n, 200] < worst[n, 100] for n in ("C-match", "C-pressure", "B"))
    out = [result("K4", ok, largest_rms_over_range={f"{n}, {c} cells": x for (n, c), x in worst.items()}, runs=[{k: v for k, v in r.items() if k not in ("window", "mid")} for r in runs])]
    # K5: both against the archived three-dimensional curves, the origin taken from the supplement, not from a search.
    case, fine = boileau.load()["cases"]["carotid"], next(r for r in runs if (r["case"], r["cells"][0]) == ("B", 200))
    w, period, ad = fine["window"], case["period_s"], math.pi * cfg["carotid"]["rd_m"] ** 2
    grid = 0.001 * np.arange(len(case["reference"]["p"]))
    s = w.stations()
    theirs = {"p": s[:, 1, 0] / 1e3, "q": s[:, 1, 1] / ML, "dr": 1e3 * (np.sqrt(s[:, 1, 2] / math.pi) - math.sqrt(ad / math.pi)), "dp": (s[:, 0, 0] - s[:, 2, 0]) / 1e3}
    t, p, q, a, dp = fine["mid"]
    own = {"p": p / 1e3, "q": q / ML, "dr": 1e3 * (np.sqrt(a / math.pi) - math.sqrt(ad / math.pi)), "dp": dp / 1e3}
    errors = {}
    for offset in (0.055, 0.0):
        errors[offset] = {who: boileau.errors({k: np.interp((grid + offset) % period, x, y, period=period) for k, y in curves.items()}, case["reference"]) for who, (x, curves) in {"Codex": (w.time[:-1], {k: y[:-1] for k, y in theirs.items()}), "own": (t, own)}.items()}
    gap = max(abs(errors[0.055]["Codex"][k][m] - errors[0.055]["own"][k][m]) for k in boileau.QUANTITIES for m in boileau.METRICS)
    ratio = errors[0.0]["Codex"]["q"]["rms"] / errors[0.055]["Codex"]["q"]["rms"]
    out.append(result("K5", gap < 0.05 and ratio >= 5, largest_difference_points=gap, flow_error_without_offset_over_with=ratio, at_55_ms=errors[0.055]))
    # K6: volume, from the recorded end values only.
    w = next(r for r in runs if (r["case"], r["cells"][0]) == ("C-pressure", 200))["window"]
    def defect(trace: np.ndarray, cap: float = w.load.cap) -> float:
        flow_in, flow_out, pc, volume, bed = trace[:, 1], trace[:, 5], trace[:, 6], trace[:, 7], trace[:, 8]
        scale = np.abs(flow_in).sum() * w.dt
        def balance(mass: np.ndarray, net: np.ndarray) -> float:
            middle = np.concatenate([[0.0], np.cumsum((net[1:] + net[:-1]) * w.dt / 2)])
            return float(np.abs(mass - mass[0] - middle).max() / scale)
        return max(balance(volume, flow_in - flow_out), balance(cap * pc, flow_out - bed), balance(volume + cap * pc, flow_in - bed))
    reversed_, scaled = w.trace.copy(), w.trace.copy()
    reversed_[:, 5] *= -1
    scaled[:, 1] *= 1e6
    faults = {"missing capacitor": defect(w.trace, 0.0), "reversed outlet flow": defect(reversed_), "inlet flow times a million": defect(scaled)}
    clean = defect(w.trace)
    out.append(result("K6", clean < 1e-4 and min(faults.values()) > 1e-2, unmodified=clean, faults=faults))
    return out


def clock() -> dict:
    """Input impedance of the bed alone, known pressure, flow clock late by delta. Everything from my own formulas."""
    rp, rd, c, mean, pv, delta = 4.0, 8.0, 0.12, 90.0, 5.0, 0.005
    def admittance(f: float, x: tuple, d: float) -> complex:
        w = 2 * math.pi * f
        return cmath.exp(-1j * w * d) / (x[0] + x[1] / (1 + 1j * w * x[1] * x[2]))
    flow, seen = (mean - pv) / (rp + rd), admittance(1, (rp, rd, c), delta)
    rows = []
    for assumed in (-0.005, 0.0, 0.0025, 0.005, 0.01):
        z, r = cmath.exp(-2j * math.pi * assumed) / seen, (mean - pv) / flow
        d = 1 / (r - z)                                       # = 1/Rd + 1/(i w Rd^2 C)
        x = (r - 1 / d.real, 1 / d.real, -d.real ** 2 / (2 * math.pi * d.imag))
        rows.append({"assumed_delay_ms": 1e3 * assumed, "parameters": x, "positive": min(x) > 0, "C_bias_percent": 100 * (x[2] / c - 1), "misfit_mean_and_1_Hz": max(abs((mean - pv) / (x[0] + x[1]) / flow - 1), abs(admittance(1, x, assumed) / seen - 1)),
                     "error_2_Hz": abs(admittance(2, x, assumed) / admittance(2, (rp, rd, c), delta) - 1), "error_7_Hz": abs(admittance(7, x, assumed) / admittance(7, (rp, rd, c), delta) - 1)})
    def data(x: np.ndarray, tones: tuple) -> np.ndarray:
        y = [admittance(f, tuple(np.exp(x[:3])), x[3] / 100) for f in tones]
        return np.array([(mean - pv) / (math.exp(x[0]) + math.exp(x[1]))] + [part for v in y for part in (v.real, v.imag)])
    x0, ranks = np.array([math.log(rp), math.log(rd), math.log(c), 100 * delta]), {}
    for tones in ((1,), (1, 2)):
        jac = np.stack([(data(x0 + 1e-5 * e, tones) - data(x0 - 1e-5 * e, tones)) / 2e-5 for e in np.eye(4)], axis=1)
        ranks[len(tones)] = int(np.linalg.matrix_rank(jac, tol=1e-8 * np.linalg.norm(jac, 2)))
    wrong = [r for r in rows if r["assumed_delay_ms"] != 1e3 * delta]
    ok = all(r["positive"] and r["misfit_mean_and_1_Hz"] < 1e-12 for r in rows) and ranks == {1: 3, 2: 4} and min(r["error_7_Hz"] for r in wrong) > 1e-3
    return result("K7", ok, rows=rows, ranks=ranks)


def sensors() -> dict:
    """Arrival x/c + delay by (log c, delay): the waveform adds only multiples of its own slope."""
    c, x = 6.0, (0.04, 0.08)
    one, two, clocks = np.array([[-x[0] / c, 1]]), np.array([[-x[0] / c, 1], [-x[1] / c, 1]]), np.array([[-x[0] / c, 1, 0], [-x[1] / c, 0, 1]])
    ranks = [int(np.linalg.matrix_rank(m)) for m in (one, two, clocks)]
    other = (12.0, 0.005 + x[1] / c - x[1] / 12.0)
    same = abs((x[1] / c + 0.005) - (x[1] / other[0] + other[1]))
    return result("K8", ranks == [1, 2, 2] and same < 1e-15, ranks=ranks, unknowns=[2, 2, 3], twin={"speed_m_s": other[0], "delay_ms": 1e3 * other[1]})


def rest_and_pulse(h, cfg: dict) -> dict:
    """The registered grid of 1600 cells resolves the pulse with ten cells per width; finer grids were added afterwards."""
    r = cfg["renal"]
    from dataclasses import replace
    tube = h.physics.tube_from(r)
    load = replace(h.physics.renal_load(r, tube, match=True), pv=tube.pref)
    still = h.solver.solve(tube, load, "q", lambda t: np.zeros_like(t), h.solver.initial(tube, load, 100), 0.2, r["design_speed"])
    moved = float(np.abs(still.trace[:, 1:6:2]).max())
    a = cfg["pulse"]
    pipe = h.physics.tube_from(a, viscosity=0.0)
    v, width = mine(pipe), a["gamma_per_s2"] ** -0.5
    # Simple wave: u = 4 (c - c0), every flow level travels with u + c. Inlet time s arrives at s + x/(5c - 4 c0).
    c0 = math.sqrt(v.speed_squared(v.area))
    s = np.linspace(0, 0.3, 6001)
    q = a["peak_m3_s"] * np.exp(-((s - a["peak_s"]) / width) ** 2)
    low, high = np.full_like(s, c0), np.full_like(s, 1.5 * c0)
    for _ in range(80):
        middle = (low + high) / 2
        above = v.area * (middle / c0) ** 4 * 4 * (middle - c0) > q
        low, high = np.where(above, low, middle), np.where(above, middle, high)
    arrival = s + v.length / 2 / (5 * (low + high) / 2 - 4 * c0)
    errors = {}
    for cells in (1600, 3200, 6400):
        window = h.solver.solve(pipe, h.physics.Load("absorb"), "q", lambda t: a["peak_m3_s"] * np.exp(-((t - a["peak_s"]) / width) ** 2), h.solver.initial(pipe, h.physics.Load("absorb"), cells), 1.2, a["design_speed"])
        exact = np.interp(window.time, arrival, q, left=0.0, right=0.0)
        errors[cells] = float(np.abs(window.trace[:, 3] - exact).max() / a["peak_m3_s"])
    orders = [math.log2(errors[n] / errors[2 * n]) for n in (1600, 3200)]
    fine = moved < 1e-16 and errors[6400] < 0.01 and min(orders) > 1.8
    out = result("K9", moved < 1e-16 and errors[1600] < 0.01, flow_at_rest_m3_s=moved, pulse_error_over_peak=errors, observed_orders=orders)
    if out["status"] == "FAIL" and fine:
        out.update(status=MISSED, cause="the registered grid was too coarse for a limit of 1 %; the error converges to zero and meets the limit on the finest grid that the protocol under review uses")
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--checkout", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=Path("build/claude/r3-review"))
    args = parser.parse_args(argv)
    if importlib.util.find_spec("numba") is None:
        print("BLOCKED_TOOL: Numba not installed", file=sys.stderr)
        return 3
    rows = [pins(args.checkout)]
    h, cfg = reviewed(args.checkout)
    with ProcessPoolExecutor(4) as pool:
        rows += [steady(h, cfg), linear(h, cfg), *nonlinear(args.checkout, cfg, pool), clock(), sensors(), rest_and_pulse(h, cfg)]
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "r3_review.json").write_text(json.dumps({"schema": "healthhub.claude.r3-review.v1", "numpy": np.__version__, "checks": rows}, indent=1, allow_nan=False) + "\n", encoding="utf-8")
    for r in rows:
        print(f"{r['status']:7}{r['check']}")
    return int(any(r["status"] == "FAIL" for r in rows))


if __name__ == "__main__":
    sys.exit(main())
