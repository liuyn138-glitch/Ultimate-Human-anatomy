"""R3 experiments: does the 1D artery with its 0D bed solve the right equations,
does the interface conserve volume, and when does wave propagation matter?

    python validation/artery_study.py --out build/claude/r3-01

Every experiment states its acceptance rule. Vessel sizes for the kidney are
synthetic. Needs NumPy.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from pathlib import Path

import numpy as np

import boileau
from analytical_reference import periodic_state
from artery import (
    ML, MMHG, RESISTANCE, Artery, Terminal, balance, harmonic, line_response, solve, steps_for,
)
from check import FAIL, PASS, prepare_output, write_json
from dataset import InputError
from spec import CASES, DRIVE, Bed

HERE = Path(__file__).resolve().parent
CAROTID = json.loads((HERE / "data/carotid_openbf.json").read_text(encoding="utf-8"))
P = CAROTID["parameters"]
CAROTID_VESSEL = Artery.from_wall(P["length_m"], P["radius_m"], P["thickness_m"], P["modulus_pa"], rho=P["rho"], mu=P["mu"], zeta=P["zeta"])
CAROTID_BED = Terminal(P["r1"], P["r2"], P["c"])
CAROTID_PERIOD = CAROTID["inlet"]["time_s"][-1]

# Synthetic renal artery: 5 cm long, 5.5 mm wide at 95 mmHg, wave speed 7 m/s.
WAVE_SPEED = 7.0
RENAL = Artery(0.05, math.pi * 2.75e-3 ** 2, 2 * 1060 * WAVE_SPEED ** 2, p_ref=95 * MMHG)


def result(name: str, question: str, rule: str, ok: bool, **data: object) -> dict:
    return {"id": name, "question": question, "rule": rule, "status": PASS if ok else FAIL, **data}


def carotid_inlet(t: float) -> float:
    return float(np.interp(t % CAROTID_PERIOD, CAROTID["inlet"]["time_s"], CAROTID["inlet"]["flow_m3_s"]))


def orders(errors: list[float]) -> list[float]:
    return [math.log2(a / b) for a, b in zip(errors, errors[1:])]


# --------------------------------------------------------------------------
# Correctness
# --------------------------------------------------------------------------

def linear_limit() -> dict:
    """Tiny waves against the exact transmission-line solution."""
    rows, ok = [], True
    for given, period in (("flow", 0.5), ("pressure", 0.25)):
        omega, errors = 2 * math.pi / period, {k: [] for k in ("p_in", "q_in", "p_out", "q_out")}
        exact = line_response(CAROTID_VESSEL, CAROTID_BED.impedance(omega), omega, given=given)
        size = 1e-9 if given == "flow" else 1.0  # m^3/s or Pa
        for cells in (16, 32, 64):
            n = steps_for(CAROTID_VESSEL, cells, period)
            r = solve(CAROTID_VESSEL, CAROTID_BED, cells=cells, dt=period / n, steps=round(11 / period) * n,
                      **{given: lambda t: size * math.cos(omega * t)}).last(n)
            for k in errors:
                errors[k].append(abs(harmonic(getattr(r, k), r.time, omega) / size / getattr(exact, k) - 1))
        for k, e in errors.items():
            if k == {"flow": "q_in", "pressure": "p_in"}[given]:
                ok &= max(e) < 1e-9
                continue
            ok &= e[-1] < 5e-6 and all(1.9 < o < 2.1 for o in orders(e))
            rows.append({"inlet": given, "period_s": period, "quantity": k, "cells": [16, 32, 64], "relative_errors": e, "orders": orders(e)})
    return result("R3-1", "微小波动是否与传输线精确解一致", "复振幅相对误差在 64 格时小于 5e-6，收敛阶在 1.9–2.1", ok, rows=rows)


def smooth_flow(t: float) -> float:
    w = 2 * math.pi * t / 1.1
    return (6.5 + 3.5 * math.sin(w) + 1.5 * math.sin(2 * w + 0.7) + 0.8 * math.sin(3 * w - 0.4)) * ML


def nonlinear_convergence() -> dict:
    """Large smooth waves on four grids; no exact solution, so successive differences."""
    waves, coarse = [], 32
    base = steps_for(CAROTID_VESSEL, coarse, 1.1)
    for factor in (1, 2, 4, 8):
        n = base * factor
        r = solve(CAROTID_VESSEL, CAROTID_BED, cells=coarse * factor, dt=1.1 / n, steps=2 * n, flow=smooth_flow).last(n)
        # Even steps share no midpoints between grids: compare harmonics instead of samples.
        waves.append([harmonic(getattr(r, k), r.time, 2 * math.pi * m / 1.1) for k in ("p_in", "p_out", "q_out") for m in (1, 2, 3)])
    gaps = [math.sqrt(sum(abs(a - b) ** 2 / abs(b) ** 2 for a, b in zip(x, y)) / 9) for x, y in zip(waves, waves[1:])]
    ok = all(1.85 < o < 2.15 for o in orders(gaps)) and gaps[-1] < 1e-4
    return result("R3-2", "大幅非线性波动是否按二阶收敛", "相邻网格之差的收敛阶在 1.85–2.15，最细一对相差小于 1e-4", ok, cells=[32, 64, 128, 256], relative_gaps=gaps, orders=orders(gaps))


def conservation() -> dict:
    """The interface, and a control in which 0.1% of the outflow is lost on purpose."""
    n = steps_for(CAROTID_VESSEL, 64, CAROTID_PERIOD)
    run = lambda leak: solve(CAROTID_VESSEL, CAROTID_BED, cells=64, dt=CAROTID_PERIOD / n, steps=4 * n, flow=carotid_inlet, leak=leak)
    good, bad = run(0.0), run(1e-3)
    size = lambda r: float(np.abs(balance(r)).max() / (r.dt * r.q_in.mean()))
    total = float(abs(balance(good).sum()) / (good.dt * good.q_in.sum()))
    end = good.last(n)
    ok = size(good) < 1e-9 and total < 1e-10 and size(bad) > 5e-4
    return result("R3-3", "一维与零维界面是否守恒", "每步体积误差小于该步流入量的 1e-9，累计小于 1e-10；故意泄漏 0.1% 的对照必须被发现", ok,
                  worst_step=size(good), accumulated=total, control_with_leak=size(bad), stored_and_released_ml=float((end.volume.max() - end.volume.min()) / ML))


def reflection() -> dict:
    """A short pulse meets a resistor. Its echo is fixed by the impedance mismatch alone."""
    v = replace(CAROTID_VESSEL, length=2.0, mu=0.0)
    zc, c = v.impedance(), math.sqrt(v.speed_squared(v.area))
    peak, width = 0.08, 0.02
    until = peak + 1.5 * v.length / c + 5 * width  # the echo has passed the middle, its own echo has not arrived
    rows, ok = [], True
    for ratio in (0.25, 1.0, 4.0):
        exact, by_area, by_peak = (ratio - 1) / (ratio + 1), [], []
        for cells in (200, 400, 800):
            dt = 0.8 * v.length / cells / c
            r = solve(v, Terminal(ratio * zc, 0.0, 0.0), cells=cells, dt=dt, steps=math.ceil(until / dt), flow=lambda t: 1e-9 * math.exp(-((t - peak) / width) ** 2))
            forward, backward = 0.5 * (r.p_mid + zc * r.q_mid), 0.5 * (r.p_mid - zc * r.q_mid)
            by_peak.append(float(backward[np.argmax(np.abs(backward))] / forward.max()))
            by_area.append(float(backward.sum() / forward.sum()))
        errors = [abs(x - exact) for x in by_peak]
        ok &= errors[-1] < 2e-3 and abs(by_area[-1] - exact) < 2e-3
        row = {"resistance_over_zc": ratio, "exact": exact, "cells": [200, 400, 800], "by_peak": by_peak, "by_area": by_area}
        if ratio != 1.0:
            row["orders_of_peak_error"] = orders(errors)
            ok &= min(row["orders_of_peak_error"]) > 1.7
        rows.append(row)
    return result("R3-4", "末端反射是否符合阻抗失配公式", "反射系数与 (R−Zc)/(R+Zc) 相差小于 0.002，峰值误差随网格至少按 1.7 阶下降，阻抗匹配时没有回波", ok, rows=rows)


# --------------------------------------------------------------------------
# Relation to the contract
# --------------------------------------------------------------------------

def contract_run(bed: Bed, scale: float, cells: int = 12, cycles: int = 5):
    v, terminal = replace(RENAL, length=RENAL.length * scale), Terminal.from_bed(bed, DRIVE.pv)
    n = steps_for(v, cells, DRIVE.period)
    flow = DRIVE.mean / bed.total_resistance
    start = (v.area_at((DRIVE.pv + DRIVE.mean) * MMHG), flow * ML, (DRIVE.pv + flow * bed.rd) * MMHG)
    return v, terminal, solve(v, terminal, cells=cells, dt=DRIVE.period / n, steps=cycles * n, pressure=lambda t: (DRIVE.pv + DRIVE.dp(t)) * MMHG, start=start).last(n)


def long_wave_limit() -> dict:
    """Shrinking the vessel must return the RCR solution, to first order in length."""
    rows, ok = [], True
    for name, bed in (("symmetric", CASES["symmetric"]["L"]), ("left_rp_x2", CASES["left_rp_x2"]["L"])):
        gaps = []
        for scale in (1.0, 0.5, 0.25, 0.125):
            v, terminal, r = contract_run(bed, scale)
            exact = [periodic_state(bed, DRIVE, float(t)) for t in r.time]
            gap_in = float(np.abs(r.q_in / ML - [s.qin for s in exact]).max())
            gap_out = float(np.abs(r.q_bed / ML - [s.qout for s in exact]).max())
            row = {"case": name, "length_cm": 100 * v.length, "largest_inflow_difference_ml_s": gap_in, "largest_outflow_difference_ml_s": gap_out,
                   "mean_inflow_ml_s": float(r.q_in.mean() / ML), "rcr_mean_ml_s": DRIVE.mean / bed.total_resistance}
            if scale == 1.0:  # deviation of the first harmonic predicted by the line
                line = line_response(v, terminal.impedance(DRIVE.omega), DRIVE.omega, area=v.area_at((DRIVE.pv + DRIVE.mean) * MMHG), given="pressure")
                computed = harmonic(r.q_in, r.time, DRIVE.omega) / (-1j * DRIVE.amplitude * MMHG)
                plain = 1 / terminal.impedance(DRIVE.omega)
                row.update(inflow_amplitude_change=abs(computed) / abs(plain) - 1, predicted_by_line=abs(line.q_in) / abs(plain) - 1)
                ok &= abs(row["inflow_amplitude_change"] - row["predicted_by_line"]) < 0.005
            gaps.append(gap_in)
            rows.append(row)
        rates = orders(gaps)
        ok &= all(0.9 < o < 1.1 for o in rates) and gaps[-1] < 0.15 * gaps[0]
        rows[-1]["orders"] = rates
    return result("R3-5", "血管缩短时是否退回现有 RCR 合同", "流入之差随长度一阶趋于零（阶 0.9–1.1），全长时的偏差与传输线预测相差小于 0.005", ok, rows=rows)


def models(v: Artery, terminal: Terminal, omega: float) -> tuple[complex, complex, complex]:
    """Input admittance: 1D line, bed alone, bed plus one lumped R-L-C element."""
    load = terminal.impedance(omega)
    series = v.length * (2 * (v.zeta + 2) * math.pi * v.mu / v.area ** 2 + 1j * omega * v.rho / v.area)
    shunt = 1j * omega * v.length * 2 * v.area / v.beta
    # Symmetric element: half of the vessel's compliance at each end.
    lumped = shunt / 2 + 1 / (series + 1 / (shunt / 2 + 1 / load))
    return line_response(v, load, omega, given="pressure").q_in, 1 / load, lumped


def when_waves_matter() -> dict:
    """Error of the two 0D models as a function of frequency and length."""
    bed, table, limits = Terminal.from_bed(CASES["symmetric"]["L"], DRIVE.pv), [], {}
    error = lambda f, scale: [abs(y / x - 1) for x, *ys in [models(replace(RENAL, length=RENAL.length * scale), bed, 2 * math.pi * f)] for y in ys]
    for f in (1, 2, 3, 5, 8, 12, 20):
        alone, lumped = error(f, 1.0)
        echo = {name: abs(line_response(RENAL, Terminal.from_bed(CASES[name]["L"], DRIVE.pv).impedance(2 * math.pi * f), 2 * math.pi * f).reflection) for name in CASES}
        table.append({"frequency_hz": f, "length_over_wavelength": f * RENAL.length / WAVE_SPEED, "bed_alone": alone, "bed_plus_lumped_vessel": lumped, "reflection": echo})
    for level in (0.01, 0.05, 0.1):
        limits[str(level)] = []
        for which in (0, 1):
            f = next((f / 100 for f in range(1, 10000) if error(f / 100, 1.0)[which] > level), None)
            limits[str(level)].append(f)
    slopes = [orders([error(2.0, s)[which] for s in (0.25, 0.125, 0.0625)])[-1] for which in (0, 1)]
    ok = abs(slopes[0] - 1) < 0.1 and slopes[1] > 1.9 and all(r["bed_plus_lumped_vessel"] < r["bed_alone"] for r in table)
    return result("R3-6", "什么时候必须保留波的传播", "只用 RCR 的误差对长度为一阶，加一个集总血管单元后至少为二阶，且在所有频率都更小", ok,
                  vessel={"length_cm": 5, "diameter_mm": 5.5, "wave_speed_m_s": WAVE_SPEED, "characteristic_impedance_mmHg_s_ml": RENAL.impedance() / RESISTANCE},
                  table=table, first_frequency_hz_above_error=limits, orders_in_length=slopes, curve=[[f / 4, *error(f / 4, 1.0)] for f in range(1, 49)])


# --------------------------------------------------------------------------
# Published case against another solver
# --------------------------------------------------------------------------

def carotid(cells: int = 126) -> dict:
    """The carotid case as set up in openBF, compared with the waveforms openBF stores."""
    n = steps_for(CAROTID_VESSEL, cells, CAROTID_PERIOD)
    r = solve(CAROTID_VESSEL, CAROTID_BED, cells=cells, dt=CAROTID_PERIOD / n, steps=4 * n, flow=carotid_inlet)
    other = CAROTID["openbf_fourth_cycle"]
    t, rows = np.array(other["time_s"]), []
    for key, unit in (("p_in", "pa"), ("p_mid", "pa"), ("p_out", "pa"), ("q_mid", "m3_s"), ("q_out", "m3_s")):
        ref = np.array(other[f"{key}_{unit}"])
        d = np.interp(t, r.time, getattr(r, key)) - ref
        rows.append({"quantity": key, "largest_difference_percent": float(100 * np.abs(d).max() / np.abs(ref).max()), "mean_difference_percent": float(100 * d.mean() / ref.mean())})
    last = r.last(n)
    ok = all(row["largest_difference_percent"] < 0.5 for row in rows)
    keep = slice(None, None, max(1, n // 200))
    return result("R3-7", "颈总动脉算例是否与 openBF 的存档波形一致", "五条波形的最大差都小于峰值的 0.5%（阈值在看到首次比较后设定）", ok, cells=cells, steps_per_cycle=n, rows=rows,
                  pressure_range_kpa=[float(last.p_mid.min() / 1e3), float(last.p_mid.max() / 1e3)], largest_courant=r.largest_courant,
                  curve={"time_s": (last.time[keep] - 3 * CAROTID_PERIOD).tolist(), "p_mid_kpa": (last.p_mid[keep] / 1e3).tolist(), "q_mid_ml_s": (last.q_mid[keep] / ML).tolist()})


def benchmark(name: str) -> dict:
    """One vessel of Boileau et al. 2015 against the 3D solution and six published codes."""
    done = boileau.compare(name)
    table = done["range_of_codes"]
    ok = all(table[q]["rms"][0] / 1.1 <= done["errors"][q]["rms"] <= 1.1 * table[q]["rms"][1] and
             done["equal_mean_flow"]["from_median"][q] <= done["farthest_code"][q] for q in boileau.QUANTITIES)
    number, title = {"carotid": ("R3-8", "颈总动脉"), "aorta": ("R3-9", "胸主动脉上段")}[name]
    return result(number, f"能否复现 Boileau 等的{title}基准（三维参考解）",
                  "四个量的 RMS 误差都在六种已发表格式的范围内（放宽 10%）；平均流量相同时，到六种格式中位数的距离不超过其中最远的一种", ok, **done)


def benchmark_carotid() -> dict:
    return benchmark("carotid")


def benchmark_aorta() -> dict:
    return benchmark("aorta")


# --------------------------------------------------------------------------
# Report
# --------------------------------------------------------------------------

EXPERIMENTS = (linear_limit, nonlinear_convergence, conservation, reflection, long_wave_limit, when_waves_matter, carotid, benchmark_carotid, benchmark_aorta)


def call(index: int) -> dict:
    return EXPERIMENTS[index]()


def study(workers: int) -> dict:
    if workers > 1:
        with ProcessPoolExecutor(workers) as pool:
            rows = list(pool.map(call, range(len(EXPERIMENTS))))
    else:
        rows = [f() for f in EXPERIMENTS]
    return {"schema": "healthhub.claude.artery.v1", "synthetic": True, "verdict": PASS if all(r["status"] == PASS for r in rows) else FAIL, "experiments": rows}


def axes(left: float, right: float, xs: tuple, ys: tuple, xname: str, fx, fy, xtext=str, ytext=str) -> list[str]:
    out = []
    for y in ys:
        out.append(f'<line x1="{left}" x2="{right}" y1="{fy(y):.1f}" y2="{fy(y):.1f}" class="g"/><text x="{left - 8}" y="{fy(y) + 4:.1f}" text-anchor="end" class="k">{ytext(y)}</text>')
    out += [f'<text x="{fx(x):.1f}" y="330" text-anchor="middle" class="k">{xtext(x)}</text>' for x in xs]
    return out + [f'<text x="{(left + right) / 2}" y="350" text-anchor="middle" class="s">{xname}</text>']


def figure(data: dict) -> str:
    by = {r["id"]: r for r in data["experiments"]}
    line = lambda pts, color: f'<polyline fill="none" stroke="{color}" stroke-width="2" stroke-linejoin="round" points="' + " ".join(f"{x:.1f},{y:.1f}" for x, y in pts) + '"/>'
    fx, fy = (lambda v: 56 + 300 * v / 12), (lambda v: 312 - 250 * v / 0.2)
    out = ['<text x="16" y="24" class="t">一段肾动脉需不需要波传播</text>', '<text x="16" y="42" class="s">相对一维解的流入误差。长 5 cm，波速 7 m/s，合成参数</text>']
    out += axes(56, 356, (0, 2, 4, 6, 8, 10, 12), (0, 0.05, 0.1, 0.15, 0.2), "频率 (Hz)", fx, fy, ytext=lambda v: f"{100 * v:g}%")
    curve = by["R3-6"]["curve"]
    out += [line([(fx(f), fy(a)) for f, a, _ in curve], "#257de0"), line([(fx(f), fy(b)) for f, _, b in curve], "#f47230")]
    out += [f'<text x="364" y="{fy(curve[-1][1]) + 4:.1f}" class="l">只用 RCR</text>', f'<text x="364" y="{fy(curve[-1][2]) - 4:.1f}" class="l">RCR 加一个</text>', f'<text x="364" y="{fy(curve[-1][2]) + 12:.1f}" class="l">集总血管单元</text>']
    gx, gy = (lambda v: 540 + 330 * v / 1.1), (lambda v: 312 - 250 * (v - 10) / 7)
    out += ['<text x="500" y="24" class="t">颈总动脉基准：与三维参考解几乎重合</text>', '<text x="500" y="42" class="s">血管中点压力 (kPa)，参考解来自 Boileau 等 2015 的补充数据</text>']
    out += axes(540, 870, (0, 0.25, 0.5, 0.75, 1.0), (10, 12, 14, 16), "时间 (s)", gx, gy, xtext=lambda v: f"{v:g}")
    own = by["R3-8"]["curves"]["p"]
    other = json.loads(boileau.STORE.read_text(encoding="utf-8"))["cases"]["carotid"]["reference"]["p"]
    out.append(line([(gx(k / 1000), gy(p)) for k, p in list(enumerate(own))[::5]], "#257de0"))
    out += [f'<circle cx="{gx(k / 1000):.1f}" cy="{gy(p):.1f}" r="3.5" fill="#f47230" stroke="#fff" stroke-width="1"/>' for k, p in list(enumerate(other))[::40]]
    out += ['<line x1="716" x2="740" y1="76" y2="76" stroke="#257de0" stroke-width="2"/><text x="748" y="80" class="l">本实现（一维）</text>', '<circle cx="728" cy="98" r="3.5" fill="#f47230"/><text x="748" y="102" class="l">三维参考解</text>']
    return "\n".join(['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 920 372" width="920" height="372" role="img" aria-label="集总模型相对一维模型的误差，以及颈总动脉基准与三维参考解的比较">',
                      '<style>text{font-family:"PingFang SC","Microsoft YaHei","Noto Sans CJK SC","WenQuanYi Zen Hei",sans-serif;fill:#16252b}.t{font-size:15px;font-weight:600}.s,.k{font-size:12px;fill:#526269}.l{font-size:12.5px}.g{stroke:#e4e9ea}</style>',
                      '<rect width="920" height="372" fill="#fff"/>', *out, "</svg>"]) + "\n"


def render(data: dict) -> str:
    lines = ["# R3 实验结果", "", f"结论：**{'通过' if data['verdict'] == PASS else '未通过'}**。肾动脉尺寸为合成值，结果只描述方程。", "",
             "| 编号 | 问题 | 判据 | 结果 |", "|---|---|---|---|"]
    return "\n".join(lines + [f"| {r['id']} | {r['question']} | {r['rule']} | {r['status']} |" for r in data["experiments"]]) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="R3 artery and bed experiments.")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=min(4, os.cpu_count() or 1))
    args = parser.parse_args(argv)
    try:
        prepare_output(args.out)
    except InputError as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2
    data = study(max(1, args.workers))
    (args.out / "r3.svg").write_text(figure(data), encoding="utf-8")
    (args.out / "r3.md").write_text(render(data), encoding="utf-8")
    write_json(args.out / "r3.json", data)
    for r in data["experiments"]:
        print(f"{r['status']} {r['id']}")
    print(data["verdict"])
    return 0 if data["verdict"] == PASS else 1


if __name__ == "__main__":
    sys.exit(main())
