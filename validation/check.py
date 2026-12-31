"""Independent validator for the HealthHub bilateral renal RCR benchmark.

Usage:
    python validation/check.py --csv examples/renal.csv \
        --summary examples/summary.json --out build/claude/audit-01

Exit status: 0 every applicable check passed, 1 at least one check failed,
2 unusable input (E_INPUT) or output directory already in use. The validator
needs only the Python standard library and never touches hh/.
"""

from __future__ import annotations

import argparse
import json
import math
import platform
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import conservation as cons
from analytical_reference import steady_flow
from dataset import InputError, Problem, Table, read_csv, read_summary, sha256
from discrete_reference import continuous_samples, leading_truncation_amplitude, transfer_solution
from spec import (
    CASES, DRIVE, SCHEMA, SCHEME, STATED_MEAN_FLOW, STEPS, TOL_CONTINUOUS_PC, TOL_DISCRETE,
    TOL_FLOW, TOL_PERIODIC, Bed, ParameterError,
)

PASS, FAIL, NOT_RUN, NOT_APPLICABLE = "PASS", "FAIL", "NOT_RUN", "NOT_APPLICABLE"

# Every error code the validator can emit, with its reader-facing meaning.
CODES = {
    "E_HEADER": "CSV 表头与合同不符",
    "E_PARSE": "单元格无法解析",
    "E_NONFINITE": "出现 NaN 或无穷大",
    "E_UNKNOWN_KEY": "未知的工况、侧别或步号",
    "E_ROW_COUNT": "总行数不符",
    "E_DUPLICATE_ROW": "主键重复",
    "E_MISSING_ROW": "缺行",
    "E_ORDER": "采样顺序错误",
    "E_TIME_GRID": "时间戳不在 kT/n 网格上",
    "E_PV": "静脉压与规定值不符",
    "E_PA_DRIVE": "驱动压与规定波形不符",
    "E_PC_DISCRETE": "储血单元压力偏离离散参考解",
    "E_PC_CONTINUOUS": "压力偏离连续解析解超过阈值",
    "E_QIN_FORMULA": "流入列不等于 (Pa-Pc)/Rp",
    "E_QOUT_FORMULA": "流出列不等于 (Pc-Pv)/Rd",
    "E_STORAGE_FORMULA": "储血列不等于 C·ΔPc/h",
    "E_QIN_DISCRETE": "流入偏离离散参考解",
    "E_QOUT_DISCRETE": "流出偏离离散参考解",
    "E_STORAGE_DISCRETE": "储血偏离离散参考解",
    "E_BALANCE_PRESSURE": "由压力重建的守恒残差超限",
    "E_BALANCE_RECORDED": "记录流量与重建储血不守恒",
    "E_BALANCE_COLUMN": "守恒列与重算值不符",
    "E_CYCLE_VOLUME": "整周期进出血量不等",
    "E_PERIODIC": "末态不是周期不动点",
    "E_MEAN_FLOW": "平均流量与解析值不符",
    "E_SYMMETRY": "对称工况左右不相等",
    "E_CONTROL_SIDE": "规定压差下未改动的右侧发生变化",
    "E_SUMMARY_SCHEMA": "汇总文件结构不符",
    "E_SUMMARY_METADATA": "汇总文件的驱动、步数或格式与规定不符",
    "E_PARAMETER_DOMAIN": "参数超出数学定义域",
    "E_SUMMARY_BED": "汇总文件的支路参数与规定不符",
    "E_SUMMARY_MEAN": "汇总文件的平均流量与重算值不符",
    "E_SUMMARY_RESIDUAL": "汇总文件声称的残差超限或与重算值不符",
}

STRUCTURE_CODES = (
    "E_HEADER", "E_PARSE", "E_NONFINITE", "E_UNKNOWN_KEY", "E_ROW_COUNT",
    "E_DUPLICATE_ROW", "E_MISSING_ROW", "E_ORDER", "E_TIME_GRID",
)
SUMMARY_KEYS = {
    "schema", "synthetic", "steps", "period_s", "pv_mmHg", "mean_dp_mmHg",
    "amplitude_mmHg", "scheme", "cases",
}
BRANCH_KEYS = {
    "bed", "mean_in", "mean_out", "analytical_mean", "periodic_error_mmHg", "max_abs_balance_ml_s",
}


class Audit:
    """Collects check records; each record is one independently decidable claim."""

    def __init__(self) -> None:
        self.records: list[dict] = []
        self.warnings: list[str] = []
        self.diagnoses: list[str] = []

    def add(self, code: str, scope: str, status: str, **extra: object) -> None:
        self.records.append({"code": code, "scope": scope, "status": status, **extra})

    def limit(self, code: str, scope: str, measured: float, limit: float, unit: str,
              step: int | None = None, strict: bool = False) -> None:
        ok = measured < limit if strict else measured <= limit  # NaN fails both
        extra: dict = {"measured": measured, "limit": limit, "unit": unit}
        if step is not None:
            extra["step"] = step
        self.add(code, scope, PASS if ok else FAIL, **extra)

    def problems(self, code: str, scope: str, found: list[Problem]) -> None:
        if found:
            self.add(code, scope, FAIL, count=len(found),
                     detail=[f"{p.where}: {p.message}" if p.where else p.message for p in found[:20]])
        else:
            self.add(code, scope, PASS)

    @property
    def failed_codes(self) -> list[str]:
        return sorted({r["code"] for r in self.records if r["status"] == FAIL})


def _number(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return None
    return float(value)


# --------------------------------------------------------------------------
# Branch checks
# --------------------------------------------------------------------------

BRANCH_CODES = (
    "E_PV", "E_PA_DRIVE", "E_PC_DISCRETE", "E_PC_CONTINUOUS", "E_QIN_FORMULA", "E_QOUT_FORMULA",
    "E_STORAGE_FORMULA", "E_QIN_DISCRETE", "E_QOUT_DISCRETE", "E_STORAGE_DISCRETE",
    "E_BALANCE_PRESSURE", "E_BALANCE_RECORDED", "E_BALANCE_COLUMN", "E_CYCLE_VOLUME",
    "E_PERIODIC", "E_MEAN_FLOW",
)


def audit_branch(audit: Audit, key: tuple[str, str], rows: list[dict], steps: int) -> dict:
    case, side = key
    bed, scope = CASES[case][side], f"{case}/{side}"
    period = DRIVE.period
    reference = transfer_solution(bed, DRIVE, steps)
    exact = continuous_samples(bed, DRIVE, steps)
    rebuilt = cons.reconstruct(rows, bed, period)
    recorded = cons.recorded_residual(rows, bed, period)
    qin, qout = cons.column(rows, "qin_ml_s"), cons.column(rows, "qout_ml_s")
    storage, pc = cons.column(rows, "storage_ml_s"), cons.column(rows, "pc_mmHg")

    def difference(left: list[float], right: list[float]) -> tuple[float, int]:
        return cons.worst([a - b for a, b in zip(left, right)])

    def compare(code: str, left: list[float], right: list[float], limit: float, unit: str,
                strict: bool = False) -> float:
        value, step = difference(left, right)
        audit.limit(code, scope, value, limit, unit, step, strict)
        return value

    drive = [DRIVE.pv + DRIVE.dp_at_step(k, steps) for k in range(1, steps + 1)]
    compare("E_PV", cons.column(rows, "pv_mmHg"), [DRIVE.pv] * steps, TOL_DISCRETE, "mmHg")
    compare("E_PA_DRIVE", cons.column(rows, "pa_mmHg"), drive, TOL_DISCRETE, "mmHg")
    pc_discrete = compare("E_PC_DISCRETE", pc, [s.pc for s in reference], TOL_DISCRETE, "mmHg")
    pc_continuous, step = difference(pc, [s.pc for s in exact])
    if steps == STEPS:
        audit.limit("E_PC_CONTINUOUS", scope, pc_continuous, TOL_CONTINUOUS_PC, "mmHg", step, strict=True)
    else:
        audit.add("E_PC_CONTINUOUS", scope, NOT_APPLICABLE, measured=pc_continuous, unit="mmHg",
                  step=step, detail=[f"threshold is defined for {STEPS} steps only"])
    compare("E_QIN_FORMULA", qin, rebuilt.qin, TOL_DISCRETE, "mL/s")
    compare("E_QOUT_FORMULA", qout, rebuilt.qout, TOL_DISCRETE, "mL/s")
    compare("E_STORAGE_FORMULA", storage, rebuilt.storage, TOL_DISCRETE, "mL/s")
    q_errors = {
        "qin": compare("E_QIN_DISCRETE", qin, [s.qin for s in reference], TOL_DISCRETE, "mL/s"),
        "qout": compare("E_QOUT_DISCRETE", qout, [s.qout for s in reference], TOL_DISCRETE, "mL/s"),
        "storage": compare("E_STORAGE_DISCRETE", storage, [s.storage for s in reference],
                           TOL_DISCRETE, "mL/s"),
    }

    pressure_residual, at_pressure = cons.worst(rebuilt.residual)
    audit.limit("E_BALANCE_PRESSURE", scope, pressure_residual, TOL_FLOW, "mL/s", at_pressure)
    recorded_max, at_recorded = cons.worst(recorded)
    audit.limit("E_BALANCE_RECORDED", scope, recorded_max, TOL_FLOW, "mL/s", at_recorded)
    balance = cons.column(rows, "balance_ml_s")
    compare("E_BALANCE_COLUMN", balance, recorded, TOL_FLOW, "mL/s")
    if not any(balance):
        audit.warnings.append(
            f"{scope}: balance_ml_s is exactly zero in every row; floating-point residuals "
            "normally are not, so the column was probably written rather than computed"
        )
    volume = cons.cycle_volume([a - b for a, b in zip(qin, qout)], period)
    audit.limit("E_CYCLE_VOLUME", scope, abs(volume), TOL_FLOW * period, "mL")
    closure = cons.periodic_closure(rows, bed, period)
    audit.limit("E_PERIODIC", scope, abs(closure), TOL_PERIODIC, "mmHg")

    analytical = steady_flow(bed, DRIVE.mean)
    if abs(analytical - STATED_MEAN_FLOW[key]) > 1e-12:
        raise AssertionError("contract table is inconsistent with its own parameters")
    mean_in, mean_out = cons.mean(qin), cons.mean(qout)
    mean_error = max(abs(mean_in - analytical), abs(mean_out - analytical))
    audit.limit("E_MEAN_FLOW", scope, mean_error, TOL_FLOW, "mL/s")
    diagnose_branch(audit, key, rows, reference, steps)
    return {
        "case": case, "side": side,
        "mean_in_ml_s": mean_in, "mean_out_ml_s": mean_out, "analytical_mean_ml_s": analytical,
        "mean_error_ml_s": mean_error, "pc_discrete_error_mmHg": pc_discrete,
        "pc_continuous_error_mmHg": pc_continuous,
        "pc_continuous_predicted_mmHg": leading_truncation_amplitude(bed, DRIVE, steps),
        "qin_discrete_error_ml_s": q_errors["qin"], "qout_discrete_error_ml_s": q_errors["qout"],
        "storage_discrete_error_ml_s": q_errors["storage"],
        "max_residual_from_pressure_ml_s": pressure_residual,
        "max_residual_from_recorded_flow_ml_s": recorded_max,
        "cycle_volume_error_ml": volume, "periodic_closure_mmHg": closure,
        "max_instantaneous_qin_minus_qout_ml_s": cons.worst([a - b for a, b in zip(qin, qout)])[0],
        "implied_parameters": cons.implied_parameters(rows, period),
    }


# --------------------------------------------------------------------------
# Root-cause hints. They never change a verdict.
# --------------------------------------------------------------------------

UNIT_RATIOS = (
    (0.06, "mL/s 被写成 L/min"), (60.0, "mL/s 被写成 mL/min"), (0.001, "mL/s 被写成 L/s"),
    (0.133322387415, "mmHg 被写成 kPa"), (133.322387415, "mmHg 被写成 Pa"),
)


def diagnose_branch(audit: Audit, key: tuple[str, str], rows: list[dict], reference: list, steps: int) -> None:
    case, side = key
    scope, bed = f"{case}/{side}", CASES[case][side]
    expected = {
        "pa_mmHg": [DRIVE.pv + DRIVE.dp_at_step(k, steps) for k in range(1, steps + 1)],
        "pc_mmHg": [s.pc for s in reference],
        "qin_ml_s": [s.qin for s in reference], "qout_ml_s": [s.qout for s in reference],
    }
    for name, values in expected.items():
        got = cons.column(rows, name)
        if cons.worst([a - b for a, b in zip(got, values)])[0] <= TOL_DISCRETE:
            continue
        for ratio, meaning in UNIT_RATIOS:
            if all(abs(a - ratio * b) <= 1e-6 * abs(ratio * b) for a, b in zip(got, values)):
                audit.diagnoses.append(f"{scope}: {name} 恒为参考值的 {ratio:g} 倍，疑为{meaning}")
    pc = cons.column(rows, "pc_mmHg")
    if cons.worst([a - b for a, b in zip(pc, expected["pc_mmHg"])])[0] > TOL_DISCRETE:
        for other_case, beds in CASES.items():
            for other_side, other_bed in beds.items():
                if other_bed == bed or other_case != case:
                    continue
                other = [s.pc for s in transfer_solution(other_bed, DRIVE, steps)]
                if cons.worst([a - b for a, b in zip(pc, other)])[0] <= TOL_DISCRETE:
                    audit.diagnoses.append(f"{scope}: 压力波形与 {other_side} 侧参考一致，疑为左右标签互换")
        for shift in (-3, -2, -1, 1, 2, 3):
            moved = [expected["pc_mmHg"][(k + shift) % steps] for k in range(steps)]
            if cons.worst([a - b for a, b in zip(pc, moved)])[0] <= TOL_DISCRETE:
                audit.diagnoses.append(f"{scope}: 压力波形相对参考整体移动 {shift:+d} 步")
    sine = math.fsum(r["pa_mmHg"] * math.sin(2 * math.pi * r["step"] / steps) for r in rows)
    cosine = math.fsum(r["pa_mmHg"] * math.cos(2 * math.pi * r["step"] / steps) for r in rows)
    phase = math.degrees(math.atan2(cosine, sine))
    if abs(phase) > 1e-6 and math.hypot(sine, cosine) > 1e-6 * steps:
        audit.diagnoses.append(f"{scope}: 驱动基波相位偏移 {phase:+.4f}°（规定为 0°）")
    implied = cons.implied_parameters(rows, DRIVE.period)
    for name in ("rp", "rd", "c"):
        value, expected_value = implied[name], getattr(bed, name)
        if value is not None and abs(value / expected_value - 1) > 1e-6:
            audit.diagnoses.append(
                f"{scope}: 由数据反推的 {name} = {value:.6g}，规定值为 {expected_value:g}")


# --------------------------------------------------------------------------
# Cross-branch and summary checks
# --------------------------------------------------------------------------

def audit_symmetry(audit: Audit, table: Table) -> None:
    pairs = (
        ("E_SYMMETRY", ("symmetric", "L"), ("symmetric", "R")),
        ("E_CONTROL_SIDE", ("symmetric", "R"), ("left_rp_x2", "R")),
    )
    for code, first, second in pairs:
        scope = f"{'/'.join(first)} vs {'/'.join(second)}"
        a, b = table.branches.get(first), table.branches.get(second)
        if a is None or b is None:
            audit.add(code, scope, NOT_RUN, detail=["branch incomplete"])
            continue
        gap = max(
            cons.worst([x[name] - y[name] for x, y in zip(a, b)])[0]
            for name in ("pc_mmHg", "qin_ml_s", "qout_ml_s")
        )
        audit.limit(code, scope, gap, TOL_DISCRETE, "native")


def audit_summary(audit: Audit, summary: dict, problems: list[Problem], branches: dict, steps: int) -> None:
    schema, metadata, domain, bed_errors, mean_errors, residual_errors = ([] for _ in range(6))
    schema += [p for p in problems if p.code == "E_SUMMARY_SCHEMA"]
    nonfinite = [p for p in problems if p.code == "E_NONFINITE"]
    if set(summary) != SUMMARY_KEYS:
        schema.append(Problem("", f"top-level keys differ: {sorted(set(summary) ^ SUMMARY_KEYS)}"))
    if summary.get("schema") != SCHEMA:
        schema.append(Problem("", f"schema is {summary.get('schema')!r}, expected {SCHEMA!r}"))
    if summary.get("synthetic") is not True:
        schema.append(Problem("", "synthetic must be true"))
    expected = {
        "steps": steps, "period_s": DRIVE.period, "pv_mmHg": DRIVE.pv,
        "mean_dp_mmHg": DRIVE.mean, "amplitude_mmHg": DRIVE.amplitude,
    }
    for name, value in expected.items():
        if _number(summary.get(name)) != value:
            metadata.append(Problem("", f"{name} is {summary.get(name)!r}, expected {value!r}"))
    if summary.get("scheme") != SCHEME:
        metadata.append(Problem("", f"scheme is {summary.get('scheme')!r}, expected {SCHEME!r}"))
    cases = summary.get("cases")
    if not isinstance(cases, dict) or set(cases) != set(CASES):
        schema.append(Problem("", "cases differ from the contract"))
        cases = cases if isinstance(cases, dict) else {}
    for case, beds in CASES.items():
        sides = cases.get(case)
        if not isinstance(sides, dict) or set(sides) != set(beds):
            schema.append(Problem("", "sides differ from the contract", case))
            sides = sides if isinstance(sides, dict) else {}
        for side, bed in beds.items():
            where, entry = f"{case}/{side}", sides.get(side)
            if not isinstance(entry, dict) or set(entry) != BRANCH_KEYS or not isinstance(entry["bed"], dict):
                schema.append(Problem("", "branch entry incomplete", where))
                continue
            claimed = entry["bed"]
            try:
                if Bed(**claimed) != bed:
                    bed_errors.append(Problem("", f"bed is {claimed}, expected "
                                              f"{{rp: {bed.rp}, rd: {bed.rd}, c: {bed.c}}}", where))
            except TypeError:
                schema.append(Problem("", f"bed keys are {sorted(claimed)}", where))
            except ParameterError as error:
                domain.append(Problem("", str(error), where))
            analytical = steady_flow(bed, DRIVE.mean)
            value = _number(entry["analytical_mean"])
            if value is None or abs(value - analytical) > TOL_FLOW:
                mean_errors.append(Problem("", f"analytical_mean is {entry['analytical_mean']!r}, "
                                           f"expected {analytical}", where))
            metrics = branches.get((case, side))
            for name in ("mean_in", "mean_out"):
                value = _number(entry[name])
                target = metrics[f"{name}_ml_s"] if metrics else analytical
                if value is None or abs(value - target) > TOL_FLOW:
                    mean_errors.append(Problem("", f"{name} is {entry[name]!r}, recomputed {target!r}", where))
            for name, limit, metric in (
                ("periodic_error_mmHg", TOL_PERIODIC, "periodic_closure_mmHg"),
                ("max_abs_balance_ml_s", TOL_FLOW, "max_residual_from_recorded_flow_ml_s"),
            ):
                value = _number(entry[name])
                if value is None or not 0 <= value <= limit:
                    residual_errors.append(Problem("", f"{name} is {entry[name]!r}, limit {limit}", where))
                elif metrics and abs(value - abs(metrics[metric])) > limit:
                    residual_errors.append(Problem("", f"{name} claims {value!r}, recomputed "
                                                   f"{abs(metrics[metric])!r}", where))
    if nonfinite:
        audit.problems("E_NONFINITE", "summary", nonfinite)
    for code, found in (
        ("E_SUMMARY_SCHEMA", schema), ("E_SUMMARY_METADATA", metadata),
        ("E_PARAMETER_DOMAIN", domain), ("E_SUMMARY_BED", bed_errors),
        ("E_SUMMARY_MEAN", mean_errors), ("E_SUMMARY_RESIDUAL", residual_errors),
    ):
        audit.problems(code, "summary", found)


# --------------------------------------------------------------------------
# Driver and reports
# --------------------------------------------------------------------------

def run_audit(csv_path: Path, summary_path: Path, steps: int = STEPS) -> dict:
    """Run every check and return a JSON-serialisable result."""
    table = read_csv(csv_path, steps)
    summary, summary_problems = read_summary(summary_path)
    audit = Audit()
    for code in STRUCTURE_CODES:
        audit.problems(code, "csv", [p for p in table.problems if p.code == code])
    metrics: dict[tuple[str, str], dict] = {}
    for case, beds in CASES.items():
        for side in beds:
            key = (case, side)
            if key in table.branches:
                metrics[key] = audit_branch(audit, key, table.branches[key], steps)
            else:
                for code in BRANCH_CODES:
                    audit.add(code, f"{case}/{side}", NOT_RUN, detail=["branch incomplete or malformed"])
    audit_symmetry(audit, table)
    audit_summary(audit, summary, summary_problems, metrics, steps)
    counts = {status: sum(r["status"] == status for r in audit.records)
              for status in (PASS, FAIL, NOT_RUN, NOT_APPLICABLE)}
    return {
        "schema": "healthhub.claude.audit.v1",
        "verdict": PASS if counts[FAIL] == 0 and counts[NOT_RUN] == 0 else FAIL,
        "error_codes": audit.failed_codes,
        "counts": counts,
        "inputs": {
            "csv": {"name": Path(csv_path).name, "sha256": sha256(csv_path)},
            "summary": {"name": Path(summary_path).name, "sha256": sha256(summary_path)},
        },
        "steps": steps,
        "python": platform.python_version(),
        "branches": list(metrics.values()),
        "checks": audit.records,
        "warnings": audit.warnings,
        "diagnoses": audit.diagnoses,
        "scope_note": "Synthetic teaching parameters. Verifies equations and data, not physiology.",
    }


def _short(value: object) -> str:
    return f"{value:.3e}" if isinstance(value, float) else str(value)


def render_report(result: dict) -> str:
    counts = result["counts"]
    lines = [
        "# 双肾 RCR 基准独立核验报告", "",
        f"**结论：{'通过' if result['verdict'] == PASS else '未通过'}**　"
        f"通过 {counts[PASS]}，失败 {counts[FAIL]}，未运行 {counts[NOT_RUN]}，不适用 {counts[NOT_APPLICABLE]}。", "",
        "参考解由 docs/MODEL.md 的规定参数独立推导，没有读取主求解器，也没有把提交的汇总值或守恒列当作真值。"
        "数据为合成教学工况，本报告不评价生理真实性。", "",
        "| 输入 | SHA-256 |", "|---|---|",
    ]
    lines += [f"| {item['name']} | `{item['sha256']}` |" for item in result["inputs"].values()]
    if result["branches"]:
        lines += ["", "## 各支路结果", "",
                  "| 工况 / 侧 | 平均流入 | 平均流出 | 解析均值 | 离散压力误差 (mmHg) | 连续压力误差 (mmHg) | 守恒残差 (mL/s) | 周期误差 (mmHg) |",
                  "|---|---:|---:|---:|---:|---:|---:|---:|"]
        for b in result["branches"]:
            residual = max(b["max_residual_from_pressure_ml_s"], b["max_residual_from_recorded_flow_ml_s"])
            lines.append(
                f"| {b['case']} / {b['side']} | {b['mean_in_ml_s']:.12g} | {b['mean_out_ml_s']:.12g} "
                f"| {b['analytical_mean_ml_s']:.12g} | {b['pc_discrete_error_mmHg']:.2e} "
                f"| {b['pc_continuous_error_mmHg']:.6f} | {residual:.2e} | {abs(b['periodic_closure_mmHg']):.2e} |")
        lines += ["", "平均流量单位为 mL/s。流量是单侧肾支路流量，不是心输出量。"]
    failures = [r for r in result["checks"] if r["status"] == FAIL]
    if failures:
        lines += ["", "## 失败项", "", "| 错误码 | 含义 | 范围 | 实测 | 阈值 | 说明 |", "|---|---|---|---|---|---|"]
        for r in failures:
            detail = "；".join(r.get("detail", [])[:3]) or (f"最大处 step {r['step']}" if "step" in r else "")
            detail = detail.replace("|", "\\|")
            lines.append(f"| {r['code']} | {CODES[r['code']]} | {r['scope']} | {_short(r.get('measured', ''))} "
                         f"| {_short(r.get('limit', ''))} | {detail} |")
    for title, key in (("可能的原因（仅供定位，不影响结论）", "diagnoses"), ("警告", "warnings")):
        if result[key]:
            lines += ["", f"## {title}", ""] + [f"- {text}" for text in result[key]]
    lines += ["", "## 全部检查", "", "| 错误码 | 检查内容（失败时的含义） | 通过 | 失败 | 未运行 | 不适用 | 最大实测 | 阈值 |",
              "|---|---|---:|---:|---:|---:|---:|---:|"]
    for code, meaning in CODES.items():
        group = [r for r in result["checks"] if r["code"] == code]
        if not group:
            continue
        values = [r["measured"] for r in group if "measured" in r]
        limits = [r["limit"] for r in group if "limit" in r]
        tally = " | ".join(str(sum(r["status"] == s for r in group)) for s in (PASS, FAIL, NOT_RUN, NOT_APPLICABLE))
        lines.append(f"| {code} | {meaning} | {tally} | {_short(max(values)) if values else ''} "
                     f"| {_short(limits[0]) if limits else ''} |")
    return "\n".join(lines) + "\n"


def prepare_output(path: Path) -> None:
    """Create a fresh output directory; earlier evidence is never overwritten."""
    if path.exists() and (not path.is_dir() or any(path.iterdir())):
        raise InputError(f"output directory {path} is in use; choose a new one")
    path.mkdir(parents=True, exist_ok=True)


def write_json(path: Path, data: object) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Independent audit of the renal RCR benchmark.")
    parser.add_argument("--csv", type=Path, required=True)
    parser.add_argument("--summary", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True, help="new, empty output directory")
    parser.add_argument("--steps", type=int, default=STEPS, help="expected samples per branch (default 240)")
    args = parser.parse_args(argv)
    try:
        if args.steps < 3:
            raise InputError("--steps must be at least 3")
        prepare_output(args.out)
    except InputError as error:
        print(f"ERROR E_INPUT: {error}", file=sys.stderr)
        return 2
    try:
        result = run_audit(args.csv, args.summary, args.steps)
    except InputError as error:
        print(f"ERROR E_INPUT: {error}", file=sys.stderr)
        write_json(args.out / "audit.json", {
            "schema": "healthhub.claude.audit.v1", "verdict": FAIL, "error_codes": ["E_INPUT"],
            "message": str(error),
        })
        return 2
    write_json(args.out / "audit.json", result)
    (args.out / "report.md").write_text(render_report(result), encoding="utf-8")
    counts = result["counts"]
    print(f"{result['verdict']}: {counts[PASS]} passed, {counts[FAIL]} failed, {counts[NOT_RUN]} not run, "
          f"{counts[NOT_APPLICABLE]} not applicable -> {args.out}")
    if result["error_codes"]:
        print("codes: " + ", ".join(result["error_codes"]))
    return 0 if result["verdict"] == PASS else 1


if __name__ == "__main__":
    sys.exit(main())
