"""R1 experiments: pressure-dependent resistance and renal autoregulation.

    python validation/regulation_study.py --out build/claude/r1-01

Every experiment states its acceptance rule. Parameters are synthetic. Results
describe the equations in regulation.py, not a person.
"""

from __future__ import annotations

import argparse
import math
import sys
from dataclasses import replace
from pathlib import Path

from check import FAIL, PASS, prepare_output, write_json
from dataset import InputError
from discrete_reference import transfer_solution
from regulation import (
    DEFAULT, OFF, Regulation, characteristic, drive_of, fixed_total_flow, hopf_point, is_monotone, lambert_w, local_fold_gain, outflow,
    refine_root, rk4, simulate, steady, steady_states, unstable_roots,
)
from spec import CASES, DRIVE, Bed

SYM, LEFT = CASES["symmetric"]["L"], CASES["left_rp_x2"]["L"]
REST = (DEFAULT.x_ref, 0.0, 0.0)
MYOGENIC = replace(DEFAULT, gain_w=0.0)
FEEDBACK = replace(DEFAULT, gain_m=0.0)


def constant(value: float):
    return lambda t: value


def result(name: str, question: str, rule: str, ok: bool, **data: object) -> dict:
    return {"id": name, "question": question, "rule": rule, "status": PASS if ok else FAIL, **data}


def degeneracy() -> dict:
    """Zero gain must reproduce the contract scheme, pulsatile and periodic."""
    n, worst = 240, 0.0
    for bed in (SYM, LEFT):
        reference = transfer_solution(bed, DRIVE, n)
        trace = simulate(bed, OFF, DRIVE.dp, 1 / n, n, (reference[-1].x, 0.0, 0.0))
        worst = max(worst, *(abs(a - s.x) for a, s in zip(trace.x[1:], reference)),
                    *(abs(a - s.qin) for a, s in zip(trace.qin[1:], reference)), *(abs(a - s.qout) for a, s in zip(trace.qout[1:], reference)))
    return result("R1-1", "关闭调节后是否退回现有 RCR", "与离散参考最大差小于 1e-9", worst < 1e-9, max_difference=worst)


def convergence() -> dict:
    """Both schemes against the independent RK4 solver on a fast, delayed, pulsatile case."""
    reg = Regulation(gain_m=0.8, tau_m=0.4, gain_w=1.2, tau_w=0.9, delay=0.5)
    duration, finest = 4, 1920
    reference = [q for _, q in rk4(LEFT, reg, DRIVE.dp, 1 / finest, duration * finest, REST)]
    coarse = [q for _, q in rk4(LEFT, reg, DRIVE.dp, 2 / finest, duration * finest // 2, REST)]
    own = max(abs(a - b) for a, b in zip(coarse, reference[::2]))
    table = []
    for theta, expected in ((1.0, 1), (0.5, 2)):
        errors = []
        for n in (60, 120, 240, 480):
            trace = simulate(LEFT, reg, DRIVE.dp, 1 / n, duration * n, REST, theta)
            errors.append(max(abs(a - b) for a, b in zip(trace.qout, reference[:: finest // n])))
        orders = [math.log2(a / b) for a, b in zip(errors, errors[1:])]
        table.append({"theta": theta, "expected_order": expected, "steps": [60, 120, 240, 480], "max_errors_ml_s": errors, "orders": orders})
    ok = all(abs(row["orders"][-1] - row["expected_order"]) < 0.05 for row in table) and own < 1e-8
    return result("R1-2", "含延迟的非线性解是否按预期阶收敛", "最末阶数与理论差小于 0.05，RK4 自身误差小于 1e-8", ok, table=table, rk4_self_difference=own)


def closed_forms() -> dict:
    """Steady solver and long simulations against explicit parametric curves."""
    worst = {"myogenic": 0.0, "feedback": 0.0, "lambert": 0.0, "dynamic": 0.0}
    for bed in (SYM, LEFT):
        for x in (30.0, 50.0, 72.0, 95.0, 130.0):
            q = x * math.exp(-MYOGENIC.myogenic(x)[0]) / bed.rd
            worst["myogenic"] = max(worst["myogenic"], abs(steady(bed, MYOGENIC, x + bed.rp * q)[1] - q))
        for q in (4.0, 7.0, 9.0, 11.0, 15.0):
            x = q * bed.rd * math.exp(FEEDBACK.feedback(q)[0])
            worst["feedback"] = max(worst["feedback"], abs(steady(bed, FEEDBACK, x + bed.rp * q)[1] - q))
        wide = replace(DEFAULT, limit_m=1e6, limit_w=1e6)  # no saturation: q = (q_ref/G) W(G c e^G / q_ref)
        for x in (50.0, 72.0, 95.0):
            c = x * math.exp(-wide.gain_m * (x / wide.x_ref - 1)) / bed.rd
            q = wide.q_ref / wide.gain_w * lambert_w(wide.gain_w * c * math.exp(wide.gain_w) / wide.q_ref)
            worst["lambert"] = max(worst["lambert"], abs(outflow(bed, wide, x) - q))
        for reg in (MYOGENIC, replace(DEFAULT, gain_w=1.0)):
            end = simulate(bed, reg, constant(100.0), 0.1, 6000, REST).qout[-1]
            worst["dynamic"] = max(worst["dynamic"], abs(end - steady(bed, reg, 100.0)[1]))
    ok = max(worst["myogenic"], worst["feedback"], worst["lambert"]) < 1e-9 and worst["dynamic"] < 1e-8
    return result("R1-3", "稳态曲线是否等于闭式解", "闭式差小于 1e-9，长时间积分差小于 1e-8", ok, max_difference_ml_s=worst)


def proximal_doubling() -> dict:
    """The hypothesis of ROADMAP.md: regulation reduces the 16.7 % loss of flow."""
    rows = []
    for scale in (0.0, 0.25, 0.5, 0.75, 1.0):
        reg = replace(DEFAULT, gain_m=DEFAULT.gain_m * scale, gain_w=DEFAULT.gain_w * scale)
        x, q = steady(LEFT, reg, DRIVE.mean)
        rows.append({"gain_scale": scale, "left_ml_s": q, "fall_percent": 100 * (1 - q / 9), "pc_minus_pv_mmHg": x, "rd_ratio": x / q / LEFT.rd})
    grid = [{"gain_m": gm, "gain_w": gw, "fall_percent": 100 * (1 - steady(LEFT, replace(DEFAULT, gain_m=gm, gain_w=gw), DRIVE.mean)[1] / 9)}
            for gm in (0.0, 0.25, 0.5, 0.75, 1.0) for gw in (0.0, 0.75, 1.5, 2.0)]
    single = {name: 100 * (1 - steady(LEFT, reg, DRIVE.mean)[1] / 9) for name, reg in (("myogenic_only", MYOGENIC), ("feedback_only", FEEDBACK))}
    falls = [r["fall_percent"] for r in rows]
    ok = abs(falls[0] - 100 / 6) < 1e-9 and all(b < a for a, b in zip(falls, falls[1:]))
    right = steady(SYM, DEFAULT, DRIVE.mean)[1]
    return result("R1-4", "规定压差时，调节能否减小左侧流量的下降", "零增益为 16.667%，且随增益单调减小", ok and abs(right - 9) < 1e-12,
                  rows=rows, gain_grid=grid, single_mechanism_fall_percent=single, right_ml_s=right)


def prescribed_total() -> dict:
    rows = []
    for name, reg in (("off", OFF), ("on", DEFAULT)):
        dp, flows = fixed_total_flow(CASES["left_rp_x2"], reg, 18.0)
        rows.append({"regulation": name, "dp_mmHg": dp, "left_ml_s": flows["L"], "right_ml_s": flows["R"], "sum_error": abs(sum(flows.values()) - 18)})
    ok = abs(rows[0]["left_ml_s"] - 18 * 10 / 22) < 1e-9 and all(r["sum_error"] < 1e-9 for r in rows)
    return result("R1-5", "规定总流量时，两侧怎样分流", "关闭调节时等于 180/22，合计误差小于 1e-9", ok, rows=rows)


def step_response() -> dict:
    """Rp of the left branch doubles at t = 0, starting from the symmetric steady state."""
    h, seconds, rows, curves = 0.05, 240, [], {}
    for name, reg in (("off", OFF), ("myogenic_only", MYOGENIC), ("both", DEFAULT)):
        trace = simulate(LEFT, reg, constant(DRIVE.mean), h, round(seconds / h), REST, 0.5)
        final = steady(LEFT, reg, DRIVE.mean)[1]
        low = min(range(len(trace.qout)), key=lambda k: trace.qout[k])
        settled = next(k for k in range(len(trace.qout) - 1, -1, -1) if abs(trace.qout[k] - final) > 0.02 * 9) + 1
        dips = trace.qout[low] < final - 1e-6  # without regulation the flow only falls towards its steady value
        rows.append({"regulation": name, "lowest_ml_s": trace.qout[low] if dips else None, "lowest_at_s": low * h if dips else None, "final_ml_s": final,
                     "end_ml_s": trace.qout[-1], "settled_within_2_percent_after_s": settled * h})
        curves[name] = [[k * h, trace.qout[k]] for k in range(0, round(90 / h) + 1, 5)]
    ok = all(abs(r["end_ml_s"] - r["final_ml_s"]) < 1e-3 for r in rows)
    return result("R1-6", "阻力突然加倍后流量怎样恢复", "240 s 时与稳态差小于 1e-3 mL/s", ok, rows=rows, curves=curves)


def curves() -> dict:
    """Steady flow against driving pressure, symmetric branch."""
    points = {}
    for name, reg in (("off", OFF), ("myogenic_only", MYOGENIC), ("both", DEFAULT)):
        points[name] = [[drive_of(SYM, reg, x), outflow(SYM, reg, x)] for x in (0.5 * k for k in range(40, 361)) if drive_of(SYM, reg, x) <= 200]
    def slope(reg: Regulation) -> float:
        return (math.log(steady(SYM, reg, 90.09)[1]) - math.log(steady(SYM, reg, 89.91)[1])) / (math.log(90.09) - math.log(89.91))
    x_slope = (1 - DEFAULT.gain_m) / (1 + DEFAULT.gain_w)
    expected = x_slope * (1 + SYM.rp / SYM.rd) / (1 + x_slope * SYM.rp / SYM.rd)
    measured = slope(DEFAULT)
    return result("R1-7", "基线附近压力变化 1% 时流量变化多少", "数值斜率与公式差小于 1e-5", abs(measured - expected) < 1e-5,
                  relative_flow_change_per_relative_pressure={"off": slope(OFF), "myogenic_only": slope(MYOGENIC), "both": measured, "formula": expected}, points=points)


def prony(samples: list[float], spacing: float) -> complex:
    """Growth rate of one oscillating mode from y[k+2] = a y[k+1] + b y[k]."""
    y0, y1, y2 = samples[:-2], samples[1:-1], samples[2:]
    dot = lambda u, v: math.fsum(p * q for p, q in zip(u, v))
    det = dot(y1, y1) * dot(y0, y0) - dot(y0, y1) ** 2
    a = (dot(y2, y1) * dot(y0, y0) - dot(y2, y0) * dot(y0, y1)) / det
    b = (dot(y2, y0) * dot(y1, y1) - dot(y2, y1) * dot(y0, y1)) / det
    radius = math.sqrt(-b)
    return complex(math.log(radius), math.acos(a / (2 * radius))) / spacing


def stability() -> dict:
    """Predicted growth rates against small perturbations of the full nonlinear solver."""
    critical, omega = hopf_point(SYM, DEFAULT)
    rows, h = [], 0.05
    for ratio in (0.8, 0.95, 1.05, 1.2):
        reg = replace(DEFAULT, gain_w=critical * ratio)
        predicted = refine_root(characteristic(SYM, reg, reg.x_ref, reg.q_ref), complex(0, omega))
        trace = simulate(SYM, reg, constant(DRIVE.mean), h, round(260 / h), (reg.x_ref, 0.0, 1e-7), 0.5)
        window = [q - reg.q_ref for q in trace.qout[round(100 / h)::round(2 / h)]]
        measured = prony(window, 2.0)
        rows.append({"gain_over_critical": ratio, "unstable_roots": unstable_roots(SYM, reg, reg.x_ref, reg.q_ref),
                     "predicted_growth_per_s": predicted.real, "measured_growth_per_s": measured.real,
                     "predicted_period_s": 2 * math.pi / predicted.imag, "measured_period_s": 2 * math.pi / measured.imag})
    ok = all(abs(r["predicted_growth_per_s"] - r["measured_growth_per_s"]) < 1e-5 and abs(r["predicted_period_s"] / r["measured_period_s"] - 1) < 1e-3
             and r["unstable_roots"] == (0 if r["gain_over_critical"] < 1 else 2) for r in rows)
    # Longest delay the default gain tolerates on the symmetric branch.
    low, high = DEFAULT.delay, 60.0
    while high - low > 0.01:
        middle = 0.5 * (low + high)
        low, high = (middle, high) if unstable_roots(SYM, replace(DEFAULT, delay=middle), 72.0, 9.0) == 0 else (low, middle)
    x, q = steady(LEFT, DEFAULT, DRIVE.mean)
    delays = [{"delay_s": d, "critical_gain": g, "period_s": 2 * math.pi / w} for d in (2.5, 5.0, 10.0, 15.0) for g, w in [hopf_point(SYM, replace(DEFAULT, delay=d))]]
    return result("R1-8", "什么时候会自发振荡", "实测增长率与预测差小于 1e-5 /s，周期差小于 0.1%，不稳定根计数正确", ok, critical_gain=critical,
                  critical_period_s=2 * math.pi / omega, longest_stable_delay_s=high, rows=rows, delay_table=delays,
                  default_gain_unstable_roots={"symmetric": unstable_roots(SYM, DEFAULT, DEFAULT.x_ref, DEFAULT.q_ref), "left_rp_x2": unstable_roots(LEFT, DEFAULT, x, q)},
                  critical_gain_left_rp_x2_at_reference=hopf_point(LEFT, DEFAULT)[0])


def cycle_of(values: list[float], h: float) -> tuple[float, float]:
    """Peak-to-peak amplitude and period from interpolated upward mean crossings."""
    level = 0.5 * (max(values) + min(values))
    crossings = [k + (level - a) / (b - a) for k, (a, b) in enumerate(zip(values, values[1:])) if a < level <= b]
    return max(values) - min(values), (crossings[-1] - crossings[0]) / (len(crossings) - 1) * h


def limit_cycle() -> dict:
    """A true limit cycle keeps its size when the step is halved and vanishes below onset."""
    critical, _ = hopf_point(SYM, DEFAULT)
    reg, rows = replace(DEFAULT, gain_w=1.3 * critical), []
    for h in (0.2, 0.1, 0.05):
        trace = simulate(SYM, reg, constant(DRIVE.mean), h, round(1600 / h), (reg.x_ref, 0.0, 0.05), 0.5)
        amplitude, period = cycle_of(trace.qout[round(1000 / h):], h)
        rows.append({"h_s": h, "peak_to_peak_ml_s": amplitude, "period_s": period, "mean_ml_s": math.fsum(trace.qout[round(1000 / h):]) / len(trace.qout[round(1000 / h):])})
    other = [q for _, q in rk4(SYM, reg, constant(DRIVE.mean), 0.1, 16000, (reg.x_ref, 0.0, 0.05))]
    amplitude, period = cycle_of(other[10000:], 0.1)
    below = simulate(SYM, replace(DEFAULT, gain_w=0.9 * critical), constant(DRIVE.mean), 0.1, 16000, (reg.x_ref, 0.0, 0.3), 0.5).qout[-600:]
    leftover = max(below) - min(below)
    ok = abs(rows[-1]["peak_to_peak_ml_s"] / amplitude - 1) < 1e-3 and abs(rows[-1]["period_s"] / period - 1) < 1e-3 and leftover < 1e-3
    return result("R1-9", "振荡是真实极限环还是数值假象", "步长减半与独立 RK4 的幅值、周期差小于 0.1%，临界以下的大扰动会消失", ok,
                  gain_over_critical=1.3, rows=rows, rk4={"peak_to_peak_ml_s": amplitude, "period_s": period}, below_onset_leftover_ml_s=leftover)


def fold() -> dict:
    """Failure mode: too strong a pressure response gives several steady states."""
    wide = replace(DEFAULT, limit_m=3.0, gain_w=0.0)
    low, high = 0.0, local_fold_gain(SYM, wide)  # certainly folded at the local limit
    while high - low > 1e-4:
        middle = 0.5 * (low + high)
        low, high = (middle, high) if is_monotone(SYM, replace(wide, gain_m=middle)) else (low, middle)
    rows, most = [], {}
    for factor in (0.98, 1.1):
        reg = replace(wide, gain_m=factor * high)
        drives = [40 + 0.5 * k for k in range(261)]
        counts = [len(steady_states(SYM, reg, dp, 600)) for dp in drives]
        most[factor] = max(counts)
        dp = drives[counts.index(max(counts))]
        rows.append({"gain_m": reg.gain_m, "dp_mmHg": dp, "states": [
            {"x_mmHg": x, "q_ml_s": q, "unstable_roots": unstable_roots(SYM, reg, x, q)} for x, q in steady_states(SYM, reg, dp)]})
    unstable = [s["unstable_roots"] for s in rows[1]["states"]]
    default_ok = all(is_monotone(bed, DEFAULT, samples=600) for bed in (SYM, LEFT))
    ok = most[0.98] == 1 and most[1.1] == 3 and unstable == [0, 1, 0] and default_ok
    return result("R1-10", "稳态解什么时候不唯一", "临界以下处处 1 个稳态，以上出现 3 个且只有中间的不稳定，默认参数始终唯一", ok,
                  monotone_limit_gain=high, local_formula_gain=local_fold_gain(SYM, wide), limit_m=wide.limit_m, rows=rows, default_is_unique=default_ok)


def pulsatile() -> dict:
    """With a heart beat the mean flow need not equal the steady flow at mean pressure."""
    n, rows, defect = 240, [], 0.0
    for name, bed in (("symmetric", SYM), ("left_rp_x2", LEFT)):
        for label, reg in (("off", OFF), ("on", DEFAULT)):
            trace = simulate(bed, reg, DRIVE.dp, 1 / n, 300 * n, (*steady(bed, reg, 90)[:1], 0.0, 0.0) if label == "off" else REST)
            last, before = trace.qout[-n:], trace.qout[-2 * n:-n]
            mean = math.fsum(last) / n
            rows.append({"case": name, "regulation": label, "mean_ml_s": mean, "steady_ml_s": steady(bed, reg, 90)[1],
                         "pulse_ml_s": max(last) - min(last), "cycle_drift_ml_s": abs(mean - math.fsum(before) / n)})
            defect = max(defect, *(abs(trace.qin[k] - trace.qout[k] - bed.c * n * (trace.x[k] - trace.x[k - 1])) for k in range(1, len(trace.x))))
    ok = all(r["cycle_drift_ml_s"] < 1e-6 for r in rows) and all(abs(r["mean_ml_s"] - r["steady_ml_s"]) < 1e-9 for r in rows if r["regulation"] == "off") and defect < 1e-9
    return result("R1-11", "心跳脉动是否改变平均流量", "周期间漂移小于 1e-6，关闭调节时均值等于稳态，守恒残差小于 1e-9", ok, rows=rows, max_mass_balance_ml_s=defect)


EXPERIMENTS = (degeneracy, convergence, closed_forms, proximal_doubling, prescribed_total, step_response, curves, stability, limit_cycle, fold, pulsatile)


def study() -> dict:
    records = [run() for run in EXPERIMENTS]
    return {"schema": "healthhub.claude.regulation.v1", "synthetic": True, "verdict": FAIL if any(r["status"] == FAIL for r in records) else PASS,
            "default_parameters": DEFAULT.__dict__, "experiments": records}


# --------------------------------------------------------------------------
# Figure: two panels, direct labels, no script
# --------------------------------------------------------------------------

SERIES = (("off", "无调节", "#257de0"), ("myogenic_only", "仅肌源性", "#f47230"), ("both", "肌源性与流量反馈", "#00b894"))


def panel(x0: float, title: str, axes: tuple, curves_: dict, labels: dict) -> list[str]:
    xmin, xmax, xticks, ymin, ymax, yticks, xname = axes
    w, h, top = 380, 250, 66
    px = lambda v: x0 + (v - xmin) / (xmax - xmin) * w
    py = lambda v: top + h - (v - ymin) / (ymax - ymin) * h
    out = [f'<text x="{x0}" y="32" class="t">{title}</text>', f'<text x="{x0}" y="52" class="s">流出 (mL/s)</text>']
    for y in yticks:
        out += [f'<path d="M{x0} {py(y):.1f}h{w}" class="g"/>', f'<text x="{x0 - 8}" y="{py(y) + 4:.1f}" class="k" text-anchor="end">{y:g}</text>']
    for x in xticks:
        out.append(f'<text x="{px(x):.1f}" y="{top + h + 18}" class="k" text-anchor="middle">{x:g}</text>')
    out.append(f'<text x="{x0 + w / 2}" y="{top + h + 38}" class="k" text-anchor="middle">{xname}</text>')
    for key, _, color in SERIES:
        points = " ".join(f"{px(a):.1f},{py(b):.1f}" for a, b in curves_[key] if xmin <= a <= xmax and ymin <= b <= ymax)
        out.append(f'<polyline points="{points}" fill="none" stroke="{color}" stroke-width="2" stroke-linejoin="round"/>')
        lx, ly = labels[key]
        name = next(n for k, n, _ in SERIES if k == key)
        out += [f'<path d="M{px(lx):.1f} {py(ly) - 4:.1f}h14" stroke="{color}" stroke-width="2"/>', f'<text x="{px(lx) + 19:.1f}" y="{py(ly):.1f}" class="l">{name}</text>']
    return out


def figure(data: dict) -> str:
    by = {r["id"]: r for r in data["experiments"]}
    body = panel(56, "左侧近端阻力在 0 秒加倍", (0, 90, (0, 15, 30, 45, 60, 75, 90), 7, 9, (7, 7.5, 8, 8.5, 9), "时间 (s)"), by["R1-6"]["curves"],
                 {"off": (52, 7.32), "myogenic_only": (52, 7.85), "both": (52, 8.72)})
    body += panel(510, "稳态流量随驱动压差的变化（对称支）", (40, 200, (40, 80, 120, 160, 200), 0, 20, (0, 5, 10, 15, 20), "驱动压差 (mmHg)"), by["R1-7"]["points"],
                  {"off": (118, 17.6), "myogenic_only": (134, 7.6), "both": (134, 5.8)})
    return "\n".join(['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 920 372" width="920" height="372" role="img" aria-label="自身调节的阶跃响应与稳态曲线，合成参数">',
                      '<style>text{font-family:"PingFang SC","Microsoft YaHei","Noto Sans CJK SC","WenQuanYi Zen Hei",sans-serif;fill:#16252b}.t{font-size:15px;font-weight:600}.s,.k{font-size:12px;fill:#526269}.l{font-size:12.5px}.g{stroke:#e4e9ea}</style>',
                      '<rect width="920" height="372" fill="#fff"/>', *body, "</svg>"]) + "\n"


def render(data: dict) -> str:
    lines = ["# R1 实验结果", "", f"结论：**{'通过' if data['verdict'] == PASS else '未通过'}**。参数为合成值，结果只描述方程。", "",
             "| 编号 | 问题 | 判据 | 结果 |", "|---|---|---|---|"]
    lines += [f"| {r['id']} | {r['question']} | {r['rule']} | {r['status']} |" for r in data["experiments"]]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="R1 autoregulation experiments.")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        prepare_output(args.out)
    except InputError as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2
    data = study()
    (args.out / "r1.svg").write_text(figure(data), encoding="utf-8")
    (args.out / "r1.md").write_text(render(data), encoding="utf-8")
    write_json(args.out / "r1.json", data)
    for r in data["experiments"]:
        print(f"{r['status']} {r['id']}")
    print(data["verdict"])
    return 0 if data["verdict"] == PASS else 1


if __name__ == "__main__":
    sys.exit(main())
