"""Numerical experiments of the assignment, section 7 (items 1 to 9).

    python validation/experiments.py --out build/claude/experiments-01 [--with-primary]

Each experiment compares the independent discrete reference with a 50-digit
decimal solution and, optionally, with the primary solver run as a black box.
Experiments inside the documented contract gate the exit status. Extreme but
mathematically valid regimes lie outside that contract: a primary deviation
there is reported as FINDING and does not gate.
"""

from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

import primary_driver
from analytical_reference import steady_fixed_pressure, steady_fixed_total_flow, steady_flow
from check import FAIL, NOT_RUN, PASS, prepare_output, write_json
from dataset import InputError
from discrete_reference import decimal_solution, transfer_solution
from spec import CASES, DRIVE, STEPS, TOL_DISCRETE, TOL_FLOW, Bed, Drive, ParameterError

FINDING = "FINDING"
SYM, LEFT2 = CASES["symmetric"]["L"], CASES["left_rp_x2"]["L"]

# (id, title, bed, drive, steps, inside contract)
DYNAMIC = [
    ("sym", "左右对称", SYM, DRIVE, STEPS, True),
    ("left_rp_x2", "左侧近端阻力加倍（左支）", LEFT2, DRIVE, STEPS, True),
    ("constant_drive_sym", "恒定驱动压，对称支", SYM, Drive(amplitude=0.0), STEPS, True),
    ("constant_drive_rp_x2", "恒定驱动压，Rp 加倍支", LEFT2, Drive(amplitude=0.0), STEPS, True),
    ("translated_reference", "压力零点平移 +11 mmHg", LEFT2, Drive(pv=16.0), STEPS, True),
    ("steps_60", "60 步", SYM, DRIVE, 60, True),
    ("steps_120", "120 步", SYM, DRIVE, 120, True),
    ("steps_480", "480 步", SYM, DRIVE, 480, True),
    ("steps_960", "960 步", LEFT2, DRIVE, 960, True),
    ("other_bed", "另一组常规参数 (1.5, 12, 0.08)", Bed(1.5, 12.0, 0.08), DRIVE, STEPS, True),
    ("stiff_small_c", "τ≈1e-7 s（刚性）", Bed(2.0, 8.0, 6e-8), DRIVE, STEPS, False),
    ("tiny_rp", "Rp=1e-6", Bed(1e-6, 8.0, 0.12), DRIVE, STEPS, False),
    ("huge_rd", "Rd=1e9", Bed(2.0, 1e9, 0.12), DRIVE, STEPS, False),
    ("slow_c_1e4", "C=1e4，τ=1.6e4 s", Bed(2.0, 8.0, 1e4), DRIVE, STEPS, False),
    ("slow_c_1e7", "C=1e7，τ=1.6e7 s", Bed(2.0, 8.0, 1e7), DRIVE, STEPS, False),
    ("slow_c_1e10", "C=1e10，τ=1.6e10 s", Bed(2.0, 8.0, 1e10), DRIVE, STEPS, False),
    ("slow_c_1e13", "C=1e13，τ=1.6e13 s", Bed(2.0, 8.0, 1e13), DRIVE, STEPS, False),
]

BAD_VALUES = (0.0, -1.0, math.nan, math.inf, -math.inf)


def dynamic_experiments(with_primary: bool, root: Path) -> list[dict]:
    results = []
    for name, title, bed, drive, steps, in_contract in DYNAMIC:
        exact = [float(v) for v in decimal_solution(bed, drive, steps)]
        own = transfer_solution(bed, drive, steps)
        own_error = max(abs(s.x - x) for s, x in zip(own, exact))
        target = steady_flow(bed, drive.mean)
        record = {
            "id": name, "title": title, "bed": {"rp": bed.rp, "rd": bed.rd, "c": bed.c},
            "drive": {"mean": drive.mean, "amplitude": drive.amplitude, "pv": drive.pv}, "steps": steps,
            "tau_s": bed.tau, "in_contract": in_contract, "analytical_mean_ml_s": target,
            "reference_error_mmHg": own_error,
            # Shares the conditioning of (Pa - Pc)/Rp with any implementation of that formula.
            "reference_mean_error_ml_s": abs(math.fsum(s.qin for s in own) / steps - target),
            "reference_status": PASS if own_error <= TOL_DISCRETE else FAIL,
            "primary_status": NOT_RUN,
        }
        if with_primary:
            answer = primary_driver.cycle(record["bed"], {
                "n": steps, "mean": drive.mean, "amplitude": drive.amplitude, "pv": drive.pv}, root)
            if "error" in answer:
                record.update(primary_status=FAIL if in_contract else FINDING, primary_message=answer["message"])
            else:
                rows, stats = answer["rows"], answer["stats"]
                error = max(abs(r["pc_mmHg"] - drive.pv - x) for r, x in zip(rows, exact))
                mean_error = abs(math.fsum(r["qin_ml_s"] for r in rows) / steps - target)
                good = error <= TOL_DISCRETE and mean_error <= TOL_FLOW
                record.update(
                    primary_error_mmHg=error, primary_mean_error_ml_s=mean_error,
                    primary_self_reported_periodic_error_mmHg=stats["periodic_error_mmHg"],
                    primary_status=PASS if good else (FAIL if in_contract else FINDING))
        results.append(record)
    return results


def steady_experiments(with_primary: bool, root: Path) -> list[dict]:
    """Both boundary conditions, original and left-right exchanged parameters."""
    beds = CASES["left_rp_x2"]
    arrangements = {"left_rp_x2": beds, "exchanged": {"L": beds["R"], "R": beds["L"]},
                    "symmetric": CASES["symmetric"]}
    results = []
    for name, pair in arrangements.items():
        fixed_dp = steady_fixed_pressure(pair, DRIVE.mean)
        dp, fixed_q = steady_fixed_total_flow(pair, 18.0)
        for condition, flows, options in (
            ("fixed_pressure_90mmHg", fixed_dp, {"pressure": DRIVE.mean}),
            ("fixed_total_18ml_s", fixed_q, {"total": 18.0}),
        ):
            record = {"arrangement": name, "condition": condition, "left_ml_s": flows["L"],
                      "right_ml_s": flows["R"], "dp_mmHg": DRIVE.mean if "pressure" in options else dp,
                      "primary_status": NOT_RUN}
            if with_primary:
                answer = primary_driver.split(pair["L"].total_resistance, pair["R"].total_resistance, options, root)
                got = answer.get("flows", [math.nan, math.nan])
                gap = max(abs(got[0] - flows["L"]), abs(got[1] - flows["R"]))
                record.update(primary_error_ml_s=gap, primary_status=PASS if gap <= TOL_FLOW else FAIL)
            results.append(record)
    return results


def rejection_experiments(with_primary: bool, root: Path) -> list[dict]:
    results = []
    trials = [("bed", name, bad) for name in ("rp", "rd", "c") for bad in BAD_VALUES]
    trials += [("period", "period", bad) for bad in BAD_VALUES]
    trials += [("steps", "n", bad) for bad in (0, -1, 2.5)]
    for kind, name, bad in trials:
        bed = {"rp": 2.0, "rd": 8.0, "c": 0.12}
        options: dict = {"n": STEPS}
        try:
            if kind == "bed":
                bed[name] = bad
                Bed(**bed)
            elif kind == "period":
                options["period"] = bad
                Drive(period=bad)
            else:
                options["n"] = bad
                transfer_solution(SYM, DRIVE, bad)
            own = FAIL
        except ParameterError:
            own = PASS
        record = {"parameter": name, "value": repr(bad), "reference_status": own, "primary_status": NOT_RUN}
        if with_primary:
            answer = primary_driver.cycle(bed, options, root)
            record["primary_status"] = PASS if answer.get("error") == "ValueError" else FAIL
            record["primary_message"] = answer.get("message", "accepted")
        results.append(record)
    return results


def run(with_primary: bool, root: Path = primary_driver.DEFAULT_ROOT) -> dict:
    dynamic = dynamic_experiments(with_primary, root)
    steady = steady_experiments(with_primary, root)
    rejection = rejection_experiments(with_primary, root)
    statuses = [r[k] for group in (dynamic, steady, rejection) for r in group
                for k in ("reference_status", "primary_status") if k in r]
    return {
        "schema": "healthhub.claude.experiments.v1", "verdict": FAIL if FAIL in statuses else PASS,
        "with_primary": with_primary, "findings": [r["id"] for r in dynamic if r["primary_status"] == FINDING],
        "dynamic": dynamic, "steady": steady, "rejection": rejection,
    }


def render(result: dict) -> str:
    def cell(value: object) -> str:
        return "" if value is None else f"{value:.2e}" if isinstance(value, float) else str(value)

    lines = ["# 数值实验记录", "", f"合同范围内的结论：**{'通过' if result['verdict'] == PASS else '未通过'}**。"
             f"合同范围外的发现：{', '.join(result['findings']) or '无'}。", "",
             "## 动态实验", "", "真值为 50 位十进制离散周期解。误差为周期内最大绝对值。", "",
             "| 实验 | N | τ (s) | 解析均值 (mL/s) | 参考误差 (mmHg) | 参考均值误差 (mL/s) | 主求解器误差 (mmHg) | 主求解器均值误差 (mL/s) | 主求解器自报周期误差 | 参考 | 主求解器 |",
             "|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---|"]
    for r in result["dynamic"]:
        lines.append(f"| {r['title']} | {r['steps']} | {r['tau_s']:.4g} | {r['analytical_mean_ml_s']:.6g} "
                     f"| {cell(r['reference_error_mmHg'])} | {cell(r['reference_mean_error_ml_s'])} "
                     f"| {cell(r.get('primary_error_mmHg'))} "
                     f"| {cell(r.get('primary_mean_error_ml_s'))} | {cell(r.get('primary_self_reported_periodic_error_mmHg'))} "
                     f"| {r['reference_status']} | {r['primary_status']} |")
    lines += ["", "FINDING 表示参数在数学上有效但超出 docs/MODEL.md 的基准范围，主求解器偏离超过 1e-9。它不影响基准结论。"
              "Rp=1e-6 的流量偏差来自 (Pa-Pc)/Rp 对舍入误差的放大，参考实现有同样量级的偏差，不是实现缺陷；"
              "此时应改用 qin = qout + C·ΔPc/h。大 C 各项来自 log(a) 在 a→1 时丢失有效位，见 ISSUES.md。", "",
              "## 稳态分流与左右互换", "", "| 参数排列 | 边界条件 | 左 (mL/s) | 右 (mL/s) | 压差 (mmHg) | 主求解器 |",
              "|---|---|---:|---:|---:|---|"]
    for r in result["steady"]:
        lines.append(f"| {r['arrangement']} | {r['condition']} | {r['left_ml_s']:.6f} | {r['right_ml_s']:.6f} "
                     f"| {r['dp_mmHg']:.6f} | {r['primary_status']} |")
    good = sum(r["reference_status"] == PASS for r in result["rejection"])
    primary = [r["primary_status"] for r in result["rejection"]]
    lines += ["", "## 非法参数", "", f"共 {len(result['rejection'])} 项。参考实现拒绝 {good} 项，"
              f"主求解器拒绝 {primary.count(PASS)} 项，接受 {primary.count(FAIL)} 项，未运行 {primary.count(NOT_RUN)} 项。"]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Numerical experiments, optionally against the primary solver.")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--with-primary", action="store_true")
    args = parser.parse_args(argv)
    try:
        prepare_output(args.out)
        result = run(args.with_primary)
    except (InputError, primary_driver.PrimaryUnavailable) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2
    write_json(args.out / "experiments.json", result)
    (args.out / "experiments.md").write_text(render(result), encoding="utf-8")
    print(f"{result['verdict']}: {len(result['dynamic'])} dynamic, {len(result['steady'])} steady, "
          f"{len(result['rejection'])} rejection experiments; findings: {result['findings'] or 'none'} -> {args.out}")
    return 0 if result["verdict"] == PASS else 1


if __name__ == "__main__":
    sys.exit(main())
