"""Fault injection: can the validator detect results that are known to be wrong?

    python validation/fault_injection.py --out build/claude/faults-01

Each case copies the committed benchmark into a temporary directory, applies one
documented mutation, and runs the real check.py command line on it. A fault
counts as detected only if the exit status is 1 and every expected error code is
reported. Controls must be accepted with exit status 0. Originals are hashed
before and after the run.
"""

from __future__ import annotations

import argparse
import copy
import json
import math
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from analytical_reference import steady_x
from check import FAIL, PASS, STRUCTURE_CODES, prepare_output, write_json
from dataset import InputError, read_csv, reference_dataset, sha256, write_csv
from spec import CASES, DRIVE, STEPS, TOL_FLOW, Bed, Drive

HERE = Path(__file__).resolve().parent
EXAMPLES = HERE.parent / "examples"
ASYM = "left_rp_x2"
MMHG_TO_KPA = 0.133322387415

Data = tuple[list[dict], dict]


@dataclass(frozen=True)
class Mutation:
    id: str
    category: str          # defect class from the assignment
    rationale: str         # why this defect is realistic (Chinese, reader-facing)
    quantity: str          # what is modified (Chinese, reader-facing)
    expected: tuple[str, ...]  # codes that must be reported; empty = must be accepted
    apply: Callable[[list[dict], dict], Data]
    newline: str = "\n"


def pick(rows: list[dict], case: str, side: str, step: int) -> dict:
    return next(r for r in rows if (r["case"], r["side"], r["step"]) == (case, side, step))


def of(rows: list[dict], case: str, side: str) -> list[dict]:
    return [r for r in rows if r["case"] == case and r["side"] == side]


# --------------------------------------------------------------------------
# Self-consistent wrong solutions, produced by deliberately defective solvers
# --------------------------------------------------------------------------

def march(bed: Bed, dp: list[float], scheme: str = "backward", x0: float | None = None) -> list[float]:
    """x_1..x_n. x0=None closes the cycle; otherwise start from x0."""
    n, mu = len(dp), (DRIVE.period / len(dp)) / bed.tau
    gain = bed.rd / bed.total_resistance
    implicit = {"backward": 1.0, "forward": 0.0, "trapezoid": 0.5}[scheme]

    def sweep(x: float) -> list[float]:
        result = []
        for k in range(n):
            force = gain * (implicit * dp[k] + (1 - implicit) * dp[k - 1])
            x = (x * (1 - (1 - implicit) * mu) + mu * force) / (1 + implicit * mu)
            result.append(x)
        return result

    if x0 is None:
        offset = sweep(0.0)[-1]
        x0 = offset / (1 - (sweep(1.0)[-1] - offset))
    return sweep(x0)


def rebuild(rows: list[dict], case: str, side: str, bed: Bed, dp: list[float], x: list[float]) -> None:
    """Overwrite one branch with a solution that is internally consistent with bed."""
    h = DRIVE.period / len(x)
    for k, row in enumerate(of(rows, case, side)):
        qin, qout = (dp[k] - x[k]) / bed.rp, x[k] / bed.rd
        storage = bed.c * (x[k] - x[k - 1]) / h
        row.update(pa_mmHg=DRIVE.pv + dp[k], pc_mmHg=DRIVE.pv + x[k], qin_ml_s=qin, qout_ml_s=qout,
                   storage_ml_s=storage, balance_ml_s=qin - qout - storage)


def drive_samples(drive: Drive = DRIVE, phase_deg: float = 0.0, n: int = STEPS) -> list[float]:
    return [drive.mean + drive.amplitude * math.sin(2 * math.pi * k / n + math.radians(phase_deg))
            for k in range(1, n + 1)]


def resolve_all(rows: list[dict], dp: list[float], **options: object) -> None:
    for case, beds in CASES.items():
        for side, bed in beds.items():
            rebuild(rows, case, side, bed, dp, march(bed, dp, **options))


# --------------------------------------------------------------------------
# Mutations
# --------------------------------------------------------------------------

def swap_labels(rows, summary):
    for row in rows:
        if row["case"] == ASYM:
            row["side"] = {"L": "R", "R": "L"}[row["side"]]
    return rows, summary


def swap_labels_and_summary(rows, summary):
    swap_labels(rows, summary)
    sides = summary["cases"][ASYM]
    sides["L"], sides["R"] = sides["R"], sides["L"]
    return rows, summary


def drop_row(rows, summary):
    rows.remove(pick(rows, ASYM, "L", 100))
    return rows, summary


def duplicate_row(rows, summary):
    index = rows.index(pick(rows, "symmetric", "R", 57))
    rows.insert(index, dict(rows[index]))
    return rows, summary


def duplicate_hides_missing(rows, summary):
    index = rows.index(pick(rows, "symmetric", "R", 57))
    rows[index + 1] = dict(rows[index])
    return rows, summary


def one_timestamp(rows, summary):
    pick(rows, ASYM, "R", 31)["time_s"] += 1e-3
    return rows, summary


def timestamps_shifted(rows, summary):
    for row in rows:
        row["time_s"] = (row["step"] - 1) * DRIVE.period / STEPS
    return rows, summary


def swap_adjacent_rows(rows, summary):
    i = rows.index(pick(rows, ASYM, "L", 80))
    rows[i], rows[i + 1] = rows[i + 1], rows[i]
    return rows, summary


def time_reversed_values(rows, summary):
    names = ("pa_mmHg", "pc_mmHg", "qin_ml_s", "qout_ml_s", "storage_ml_s", "balance_ml_s")
    branch = of(rows, ASYM, "L")
    values = [[row[n] for n in names] for row in branch]
    for row, old in zip(branch, reversed(values)):
        row.update(zip(names, old))
    return rows, summary


def scale(names: tuple[str, ...], factor: float):
    def apply(rows, summary):
        for row in rows:
            for name in names:
                row[name] *= factor
        return rows, summary
    return apply


def bump(name: str, amount: float, case: str = ASYM, side: str = "L", step: int = 120):
    def apply(rows, summary):
        pick(rows, case, side, step)[name] += amount
        return rows, summary
    return apply


def set_value(name: str, value: float):
    def apply(rows, summary):
        pick(rows, "symmetric", "L", 7)[name] = value
        return rows, summary
    return apply


def wrong_compliance(factor: float):
    def apply(rows, summary):
        bed = CASES[ASYM]["L"]
        wrong, dp = Bed(bed.rp, bed.rd, bed.c * factor), drive_samples()
        rebuild(rows, ASYM, "L", wrong, dp, march(wrong, dp))
        return rows, summary
    return apply


def swapped_rp_rd(rows, summary):
    bed = CASES[ASYM]["L"]
    wrong, dp = Bed(bed.rd, bed.rp, bed.c), drive_samples()
    rebuild(rows, ASYM, "L", wrong, dp, march(wrong, dp))
    return rows, summary


def resistive_only(rows, summary):
    dp = drive_samples()
    for case, beds in CASES.items():
        for side, bed in beds.items():
            rebuild(rows, case, side, bed, dp, [steady_x(bed, d) for d in dp])
            for row in of(rows, case, side):
                row["storage_ml_s"] = row["balance_ml_s"] = 0.0
    return rows, summary


def storage_column_zero(rows, summary):
    for row in rows:
        row["storage_ml_s"] = 0.0
        row["balance_ml_s"] = row["qin_ml_s"] - row["qout_ml_s"]
    return rows, summary


def forcing_phase(degrees: float):
    def apply(rows, summary):
        resolve_all(rows, drive_samples(phase_deg=degrees))
        return rows, summary
    return apply


def lag_pressure_one_step(rows, summary):
    """Pc delayed by one sample relative to Pa; flows and columns follow."""
    for case, beds in CASES.items():
        for side, bed in beds.items():
            dp = drive_samples()
            x = march(bed, dp)
            rebuild(rows, case, side, bed, dp, x[-1:] + x[:-1])
    return rows, summary


def shift_everything_one_step(rows, summary):
    dp = drive_samples()
    resolve_all(rows, dp[-1:] + dp[:-1])
    return rows, summary


def initial_value(kind: str):
    def apply(rows, summary):
        dp = drive_samples()
        for case, beds in CASES.items():
            for side, bed in beds.items():
                x0 = 0.0 if kind == "rest" else steady_x(bed, DRIVE.mean)
                rebuild(rows, case, side, bed, dp, march(bed, dp, x0=x0))
                # A defective solver would report its own first step relative to x0.
                first = of(rows, case, side)[0]
                h = DRIVE.period / STEPS
                first["storage_ml_s"] = bed.c * (first["pc_mmHg"] - DRIVE.pv - x0) / h
                first["balance_ml_s"] = first["qin_ml_s"] - first["qout_ml_s"] - first["storage_ml_s"]
        return rows, summary
    return apply


def scheme(name: str):
    def apply(rows, summary):
        resolve_all(rows, drive_samples(), scheme=name)
        for row in rows:
            row["balance_ml_s"] = 0.0
        return rows, summary
    return apply


def amplitude_changed(rows, summary):
    resolve_all(rows, drive_samples(Drive(amplitude=14.0)))
    summary["amplitude_mmHg"] = 14
    return rows, summary


def bed_value(name: str, value: float):
    def apply(rows, summary):
        summary["cases"][ASYM]["L"]["bed"][name] = value
        return rows, summary
    return apply


def summary_statistics(rows, summary):
    entry = summary["cases"][ASYM]["L"]
    entry.update(mean_in=8.0, mean_out=8.0, analytical_mean=8.0)
    return rows, summary


def summary_residuals(rows, summary):
    entry = summary["cases"][ASYM]["L"]
    entry.update(periodic_error_mmHg=0.02, max_abs_balance_ml_s=0.02)
    return rows, summary


def coordinated(rows, summary):
    """Data, summary and balance column altered together so that they agree."""
    for row in of(rows, ASYM, "L"):
        row["qin_ml_s"] += 0.3
        row["qout_ml_s"] += 0.3
        row["balance_ml_s"] = 0.0
    entry = summary["cases"][ASYM]["L"]
    entry.update(mean_in=entry["mean_in"] + 0.3, mean_out=entry["mean_out"] + 0.3, analytical_mean=7.8,
                 max_abs_balance_ml_s=0.0)
    return rows, summary


def coordinated_parameters(rows, summary):
    """Another bed, solved correctly and declared consistently in the summary."""
    wrong, dp = Bed(5.0, 8.0, 0.12), drive_samples()
    rebuild(rows, ASYM, "L", wrong, dp, march(wrong, dp))
    entry, mean = summary["cases"][ASYM]["L"], 90 / 13
    entry["bed"]["rp"] = 5.0
    entry.update(mean_in=mean, mean_out=mean, analytical_mean=mean)
    return rows, summary


def masked_corruption(rows, summary):
    pick(rows, ASYM, "L", 120)["qin_ml_s"] += 0.5
    for row in rows:
        row["balance_ml_s"] = 0.0
    return rows, summary


def balance_noise(rows, summary):
    for row in of(rows, ASYM, "R"):
        row["balance_ml_s"] = 1e-3
    return rows, summary


def zero_balance(rows, summary):
    for row in rows:
        row["balance_ml_s"] = 0.0
    return rows, summary


def pressure_zero_shift(rows, summary):
    for row in rows:
        row["pa_mmHg"] += 5.0
        row["pc_mmHg"] += 5.0
    return rows, summary


def exchange_flow_columns(rows, summary):
    for row in rows:
        row["qin_ml_s"], row["qout_ml_s"] = row["qout_ml_s"], row["qin_ml_s"]
    return rows, summary


def rounded(rows, summary):
    for row in rows:
        for name in ("pa_mmHg", "pc_mmHg", "qin_ml_s", "qout_ml_s", "storage_ml_s"):
            row[name] = round(row[name], 4)
    return rows, summary


def missing_branch(rows, summary):
    return [r for r in rows if (r["case"], r["side"]) != ("symmetric", "R")], summary


def not_synthetic(rows, summary):
    summary["synthetic"] = False
    return rows, summary


def summary_nan(rows, summary):
    summary["cases"]["symmetric"]["L"]["mean_in"] = math.nan
    return rows, summary


def identity(rows, summary):
    return rows, summary


def replace_by_reference(rows, summary):
    return reference_dataset()


def tiny_noise(rows, summary):
    for row in rows:
        row["qin_ml_s"] += 1e-11 * (-1) ** row["step"]
    return rows, summary


def reversed_json(rows, summary):
    return rows, dict(reversed(summary.items()))


WAVE = ("E_PC_DISCRETE", "E_QIN_DISCRETE", "E_QOUT_DISCRETE")

FAULTS = [
    Mutation("swap_labels", "swapped_labels", "导出时左右标签互换", "非对称工况的 side 列",
             (*WAVE, "E_MEAN_FLOW", "E_CONTROL_SIDE"), swap_labels),
    Mutation("swap_labels_and_summary", "swapped_labels", "数据与汇总同时互换，两份文件彼此一致", "side 列与汇总参数",
             (*WAVE, "E_MEAN_FLOW", "E_SUMMARY_BED"), swap_labels_and_summary),
    Mutation("missing_row", "missing_rows", "写文件时丢失一行", "删去 step 100", ("E_MISSING_ROW", "E_ROW_COUNT"), drop_row),
    Mutation("missing_branch", "missing_rows", "整条支路没有写出", "删去对称工况右支", ("E_MISSING_ROW", "E_ROW_COUNT"), missing_branch),
    Mutation("duplicate_row", "duplicated_rows", "重复写入一行", "重复 step 57", ("E_DUPLICATE_ROW", "E_ROW_COUNT"), duplicate_row),
    Mutation("duplicate_hides_missing", "duplicated_rows", "重复一行并覆盖下一行，总行数不变", "step 58 被 step 57 替换",
             ("E_DUPLICATE_ROW", "E_MISSING_ROW"), duplicate_hides_missing),
    Mutation("one_timestamp", "incorrect_timestamps", "单个时间戳偏移 1 ms", "step 31 的 time_s", ("E_TIME_GRID",), one_timestamp),
    Mutation("timestamps_shifted", "incorrect_timestamps", "把步末时间误写成步首时间", "全部 time_s 前移一步",
             ("E_TIME_GRID",), timestamps_shifted),
    Mutation("swap_adjacent_rows", "sampling_order", "相邻两行次序颠倒", "step 80 与 81", ("E_ORDER",), swap_adjacent_rows),
    Mutation("time_reversed_values", "sampling_order", "步号递增但数值按时间倒序", "左支全部物理列",
             ("E_PA_DRIVE", *WAVE, "E_BALANCE_PRESSURE"), time_reversed_values),
    Mutation("pressure_kpa", "pressure_units", "kPa 数值标成 mmHg", "三个压力列 ×0.13332",
             ("E_PV", "E_PA_DRIVE", "E_PC_DISCRETE", "E_QIN_FORMULA"), scale(("pa_mmHg", "pv_mmHg", "pc_mmHg"), MMHG_TO_KPA)),
    Mutation("pressure_zero_shift", "pressure_units", "只平移动脉压与储血压，静脉压没有同步", "pa、pc 加 5 mmHg",
             ("E_PA_DRIVE", "E_PC_DISCRETE", "E_QOUT_FORMULA"), pressure_zero_shift),
    Mutation("flow_l_min", "flow_units", "L/min 数值标成 mL/s", "四个流量列 ×0.06",
             ("E_QIN_FORMULA", "E_QOUT_FORMULA", "E_MEAN_FLOW", "E_BALANCE_RECORDED"),
             scale(("qin_ml_s", "qout_ml_s", "storage_ml_s", "balance_ml_s"), 0.06)),
    Mutation("corrupt_inlet", "corrupted_inlet", "单个流入值损坏", "step 120 的 qin 加 0.01 mL/s",
             ("E_QIN_FORMULA", "E_QIN_DISCRETE", "E_BALANCE_RECORDED", "E_BALANCE_COLUMN", "E_MEAN_FLOW"), bump("qin_ml_s", 0.01)),
    Mutation("corrupt_outlet", "corrupted_outlet", "单个流出值损坏", "step 120 的 qout 加 0.01 mL/s",
             ("E_QOUT_FORMULA", "E_QOUT_DISCRETE", "E_BALANCE_RECORDED", "E_BALANCE_COLUMN", "E_MEAN_FLOW"), bump("qout_ml_s", 0.01)),
    Mutation("wrong_compliance", "incorrect_compliance", "求解时用了 C=0.10，声明仍为 0.12", "左支整体按错误 C 重解",
             (*WAVE, "E_BALANCE_RECORDED", "E_STORAGE_FORMULA", "E_PERIODIC"), wrong_compliance(0.1 / 0.12)),
    Mutation("omitted_storage", "omitted_storage", "漏掉 C·dPc/dt，退化为纯阻力网络", "全部支路按 qin=qout 重解",
             (*WAVE, "E_BALANCE_PRESSURE", "E_STORAGE_FORMULA", "E_PC_CONTINUOUS"), resistive_only),
    Mutation("storage_column_zero", "omitted_storage", "解正确但储血列没有写出", "storage=0，balance=qin-qout",
             ("E_STORAGE_FORMULA", "E_BALANCE_COLUMN"), storage_column_zero),
    Mutation("phase_cosine", "forcing_phase", "用余弦代替正弦驱动，其余自洽", "驱动相位 +90°",
             ("E_PA_DRIVE", *WAVE, "E_PC_CONTINUOUS"), forcing_phase(90.0)),
    Mutation("phase_1deg", "forcing_phase", "小相位误差，守恒与均值都正常", "驱动相位 +1°",
             ("E_PA_DRIVE", *WAVE), forcing_phase(1.0)),
    Mutation("lag_pressure", "temporal_displacement", "Pc 比 Pa 滞后一个采样", "pc 循环移动一步",
             (*WAVE, "E_BALANCE_PRESSURE"), lag_pressure_one_step),
    Mutation("shift_all_one_step", "temporal_displacement", "整个解移动一步，内部完全自洽", "全部物理列循环移动一步",
             ("E_PA_DRIVE", *WAVE), shift_everything_one_step),
    Mutation("nan_value", "non_finite", "出现 NaN", "step 7 的 pc", ("E_NONFINITE",), set_value("pc_mmHg", math.nan)),
    Mutation("inf_value", "non_finite", "出现无穷大", "step 7 的 qin", ("E_NONFINITE",), set_value("qin_ml_s", math.inf)),
    Mutation("summary_nan", "non_finite", "汇总均值为 NaN", "mean_in", ("E_NONFINITE", "E_SUMMARY_MEAN"), summary_nan),
    Mutation("negative_resistance", "negative_resistance", "负阻力", "汇总中左支 rp=-4", ("E_PARAMETER_DOMAIN",), bed_value("rp", -4.0)),
    Mutation("zero_compliance", "zero_compliance", "零顺应性使 τ=0，动态方程退化", "汇总中左支 c=0", ("E_PARAMETER_DOMAIN",), bed_value("c", 0.0)),
    Mutation("start_from_rest", "periodic_initialization", "从零压起步，只算一个周期", "周期初值 x0=0",
             ("E_PC_DISCRETE", "E_PERIODIC", "E_BALANCE_PRESSURE", "E_CYCLE_VOLUME", "E_MEAN_FLOW"), initial_value("rest")),
    Mutation("start_from_steady", "periodic_initialization", "以稳态均值作周期初值，偏差较小", "x0 取稳态值",
             ("E_PC_DISCRETE", "E_PERIODIC", "E_BALANCE_PRESSURE"), initial_value("steady")),
    Mutation("summary_statistics", "coordinated_summary", "三个均值一起改成 8.0", "汇总统计", ("E_SUMMARY_MEAN",), summary_statistics),
    Mutation("summary_residuals", "coordinated_summary", "汇总中的两项残差一起改大", "汇总残差", ("E_SUMMARY_RESIDUAL",), summary_residuals),
    Mutation("coordinated_all", "coordinated_summary", "数据、汇总、守恒列一起改，彼此吻合", "流入流出各加 0.3",
             ("E_QIN_FORMULA", "E_QOUT_FORMULA", "E_MEAN_FLOW", "E_SUMMARY_MEAN"), coordinated),
    Mutation("coordinated_parameters", "coordinated_summary", "换一组参数正确求解并如实声明", "左支 Rp=5",
             (*WAVE, "E_SUMMARY_BED", "E_SUMMARY_MEAN", "E_MEAN_FLOW"), coordinated_parameters),
    Mutation("masked_corruption", "falsified_balance", "流量损坏后把守恒列清零掩盖", "qin 加 0.5，balance=0",
             ("E_QIN_FORMULA", "E_BALANCE_RECORDED", "E_BALANCE_COLUMN"), masked_corruption),
    Mutation("balance_noise", "falsified_balance", "守恒列与数据无关", "balance=1e-3", ("E_BALANCE_COLUMN",), balance_noise),
    # The outflow waveform is invariant under Rp <-> Rd (see DERIVATION.md section 7),
    # so E_QOUT_DISCRETE is deliberately absent from the expectation.
    Mutation("swapped_rp_rd", "additional", "Rp 与 Rd 互换，总阻力、均值与流出波形都不变", "左支按 (8, 4) 重解",
             ("E_PC_DISCRETE", "E_QIN_DISCRETE", "E_BALANCE_PRESSURE"), swapped_rp_rd),
    Mutation("forward_euler", "additional", "改用显式欧拉，仍为一阶收敛", "全部支路换格式",
             ("E_PC_DISCRETE", "E_BALANCE_PRESSURE"), scheme("forward")),
    Mutation("trapezoid_rule", "additional", "改用梯形格式，比规定格式更准", "全部支路换格式",
             ("E_PC_DISCRETE", "E_BALANCE_PRESSURE"), scheme("trapezoid")),
    Mutation("amplitude_changed", "additional", "幅值改为 14，数据与声明一致", "驱动幅值",
             ("E_PA_DRIVE", *WAVE, "E_SUMMARY_METADATA"), amplitude_changed),
    Mutation("exchange_flow_columns", "additional", "流入与流出列互换", "两个流量列",
             ("E_QIN_FORMULA", "E_QOUT_FORMULA", "E_BALANCE_RECORDED"), exchange_flow_columns),
    Mutation("rounded", "additional", "输出只保留四位小数", "五个数值列",
             ("E_PC_DISCRETE", "E_BALANCE_RECORDED"), rounded),
    Mutation("not_synthetic", "additional", "合成标记被改为 false", "summary.synthetic", ("E_SUMMARY_SCHEMA",), not_synthetic),
]

CONTROLS = [
    Mutation("control_unchanged", "control", "原始数据", "无改动", (), identity),
    Mutation("control_crlf", "control", "Windows 换行", "行结束符", (), identity, "\r\n"),
    Mutation("control_reference", "control", "由独立参考解生成的数据", "全部数值", (), replace_by_reference),
    Mutation("control_tiny_noise", "control", "低于阈值两个量级的扰动", "qin ±1e-11", (), tiny_noise),
    Mutation("control_json_order", "control", "汇总键的次序不同", "JSON 键序", (), reversed_json),
    Mutation("control_zero_balance", "control", "正确数据的守恒列全为零，与真实残差相差 1e-13", "balance=0，应通过并给出警告", (), zero_balance),
]

REQUIRED_CATEGORIES = (
    "swapped_labels", "missing_rows", "duplicated_rows", "incorrect_timestamps", "sampling_order",
    "pressure_units", "flow_units", "corrupted_inlet", "corrupted_outlet", "incorrect_compliance",
    "omitted_storage", "forcing_phase", "temporal_displacement", "non_finite", "negative_resistance",
    "zero_compliance", "periodic_initialization", "coordinated_summary", "falsified_balance",
)

# What weaker validators would have seen. The first one trusts the submitted column.
GROUPS = {
    "rebuilt_conservation": {"E_BALANCE_PRESSURE", "E_BALANCE_RECORDED", "E_BALANCE_COLUMN", "E_CYCLE_VOLUME", "E_PERIODIC"},
    "mean_flow": {"E_MEAN_FLOW"},
    "continuous_only": {"E_PC_CONTINUOUS"},
    "discrete_reference": {"E_PC_DISCRETE", "E_QIN_DISCRETE", "E_QOUT_DISCRETE", "E_STORAGE_DISCRETE", "E_PA_DRIVE", "E_PV"},
    "structure": set(STRUCTURE_CODES),
    "summary": {"E_SUMMARY_SCHEMA", "E_SUMMARY_METADATA", "E_PARAMETER_DOMAIN", "E_SUMMARY_BED", "E_SUMMARY_MEAN", "E_SUMMARY_RESIDUAL"},
}


def execute(mutation: Mutation, rows: list[dict], summary: dict, folder: Path) -> dict:
    """Mutate copies, run the command line, and compare with the expectation."""
    folder.mkdir(parents=True)
    bad_rows, bad_summary = mutation.apply(copy.deepcopy(rows), copy.deepcopy(summary))
    write_csv(folder / "renal.csv", bad_rows, mutation.newline)
    (folder / "summary.json").write_text(json.dumps(bad_summary), encoding="utf-8")
    done = subprocess.run(
        [sys.executable, str(HERE / "check.py"), "--csv", str(folder / "renal.csv"),
         "--summary", str(folder / "summary.json"), "--out", str(folder / "audit")],
        capture_output=True, text=True, timeout=120)
    audit = json.loads((folder / "audit" / "audit.json").read_text(encoding="utf-8"))
    observed = audit["error_codes"]
    missed = sorted(set(mutation.expected) - set(observed))
    ok = done.returncode == 1 and not missed if mutation.expected else done.returncode == 0 and not observed
    balance = [r["balance_ml_s"] for r in bad_rows]
    groups = {name: bool(codes & set(observed)) for name, codes in GROUPS.items()}
    groups["submitted_balance_column"] = not all(abs(v) <= TOL_FLOW for v in balance)
    return {
        "id": mutation.id, "category": mutation.category, "rationale": mutation.rationale,
        "quantity": mutation.quantity, "expected": "DETECT" if mutation.expected else "ACCEPT",
        "expected_codes": list(mutation.expected), "observed_codes": observed, "missing_codes": missed,
        "exit_status": done.returncode, "warnings": len(audit["warnings"]),
        "diagnoses": audit["diagnoses"][:4], "seen_by": groups, "result": PASS if ok else FAIL,
    }


def detection_limits(rows: list[dict], summary: dict, scratch: Path) -> list[dict]:
    """Smallest tested perturbation that is rejected, scanning decades upward."""
    sweeps = [
        ("单点 qin 偏差 (mL/s)", [10.0**e for e in range(-12, -5)], lambda s: bump("qin_ml_s", s)),
        ("左支 C 的相对误差", [10.0**e for e in range(-12, -5)], lambda s: wrong_compliance(1 + s)),
        ("驱动相位误差 (°)", [10.0**e for e in range(-11, -4)], forcing_phase),
    ]
    limits = []
    for number, (label, sizes, factory) in enumerate(sweeps):
        accepted, rejected = [], []
        for size in sizes:
            probe = Mutation("probe", "sweep", "", "", ("ANY",), factory(size))
            outcome = execute(probe, rows, summary, scratch / f"sweep{number}-{size:.0e}")
            (accepted if outcome["exit_status"] == 0 else rejected).append(size)
        limits.append({"quantity": label, "largest_accepted": max(accepted, default=None),
                       "smallest_rejected": min(rejected, default=None),
                       "monotone": not accepted or not rejected or max(accepted) < min(rejected)})
    return limits


def run(csv_path: Path, summary_path: Path) -> dict:
    before = sha256(csv_path), sha256(summary_path)
    table = read_csv(csv_path)
    if table.problems:
        raise InputError("the benchmark itself is malformed")
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory() as d:
        records = [execute(m, table.rows, summary, Path(d) / m.id) for m in CONTROLS + FAULTS]
        limits = detection_limits(table.rows, summary, Path(d))
    untouched = before == (sha256(csv_path), sha256(summary_path))
    faults = [r for r in records if r["expected"] == "DETECT"]
    controls = [r for r in records if r["expected"] == "ACCEPT"]
    good = untouched and all(r["result"] == PASS for r in records)
    return {
        "schema": "healthhub.claude.faults.v1", "verdict": PASS if good else FAIL,
        "originals_untouched": untouched, "csv_sha256": before[0], "summary_sha256": before[1],
        "faults": len(faults), "faults_detected": sum(r["result"] == PASS for r in faults),
        "controls": len(controls), "controls_accepted": sum(r["result"] == PASS for r in controls),
        "categories": sorted({r["category"] for r in faults}),
        "seen_by": {name: sum(r["seen_by"][name] for r in faults)
                    for name in ("submitted_balance_column", *GROUPS)},
        "detection_limits": limits, "records": records,
    }


GROUP_TITLES = {
    "submitted_balance_column": "只看提交的守恒列", "rebuilt_conservation": "重建守恒与周期性",
    "mean_flow": "平均流量", "continuous_only": "连续解阈值 0.08", "discrete_reference": "离散参考解",
    "structure": "结构检查", "summary": "汇总检查",
}


def render(result: dict) -> str:
    lines = ["# 错误注入报告", "",
             f"结论：**{'通过' if result['verdict'] == PASS else '未通过'}**。"
             f"注入 {result['faults']} 种缺陷，检出 {result['faults_detected']} 种。"
             f"对照 {result['controls']} 组，正确接受 {result['controls_accepted']} 组。"
             f"原始文件{'未被改动' if result['originals_untouched'] else '被改动'}。", "",
             "判定规则：缺陷须使 `check.py` 以状态 1 退出，并报告全部预期错误码；对照须以状态 0 退出且无错误码。", "",
             "## 逐项结果", "", "| 编号 | 科学依据 | 改动量 | 预期错误码 | 实际错误码 | 退出 | 结果 |", "|---|---|---|---|---|---:|---|"]
    for r in result["records"]:
        lines.append(f"| {r['id']} | {r['rationale']} | {r['quantity']} | {', '.join(r['expected_codes']) or '（应接受）'} "
                     f"| {', '.join(r['observed_codes']) or '无'} | {r['exit_status']} | {r['result']} |")
    names = list(GROUP_TITLES)
    lines += ["", "## 只用一类检查能发现多少缺陷", "", "| 检查类别 | 发现数 / 总数 |", "|---|---:|"]
    lines += [f"| {GROUP_TITLES[n]} | {result['seen_by'][n]} / {result['faults']} |" for n in names]
    lines += ["", "| 编号 | " + " | ".join(GROUP_TITLES[n] for n in names) + " |", "|---|" + ":-:|" * len(names)]
    for r in result["records"]:
        if r["expected"] == "DETECT":
            lines.append(f"| {r['id']} | " + " | ".join("●" if r["seen_by"][n] else "" for n in names) + " |")
    lines += ["", "## 检出下限", "", "按数量级递增扫描。阈值为 1e-9。", "",
              "| 扰动 | 仍被接受的最大值 | 被拒绝的最小值 | 单调 |", "|---|---:|---:|---|"]
    for r in result["detection_limits"]:
        cells = ["—" if v is None else f"{v:.0e}" for v in (r["largest_accepted"], r["smallest_rejected"])]
        lines.append(f"| {r['quantity']} | {cells[0]} | {cells[1]} | {'是' if r['monotone'] else '否'} |")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Fault-injection campaign for validation/check.py.")
    parser.add_argument("--csv", type=Path, default=EXAMPLES / "renal.csv")
    parser.add_argument("--summary", type=Path, default=EXAMPLES / "summary.json")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        prepare_output(args.out)
        result = run(args.csv, args.summary)
    except InputError as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2
    write_json(args.out / "faults.json", result)
    (args.out / "faults.md").write_text(render(result), encoding="utf-8")
    print(f"{result['verdict']}: {result['faults_detected']}/{result['faults']} faults detected, "
          f"{result['controls_accepted']}/{result['controls']} controls accepted -> {args.out}")
    for r in result["records"]:
        if r["result"] == FAIL:
            print(f"  {r['id']}: exit {r['exit_status']}, missing {r['missing_codes']}, observed {r['observed_codes']}")
    return 0 if result["verdict"] == PASS else 1


if __name__ == "__main__":
    sys.exit(main())
