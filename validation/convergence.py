"""Temporal refinement study for backward Euler.

    python validation/convergence.py --out build/claude/convergence-01 [--with-primary]

"reference" rows verify this package's own discrete solution against the exact
continuous solution. "primary" rows verify files that the primary solver wrote
at each resolution through primary_driver.py. The two are never mixed.
"""

from __future__ import annotations

import argparse
import math
import sys
import tempfile
from pathlib import Path

import primary_driver
from check import PASS, FAIL, prepare_output, run_audit, write_json
from dataset import InputError, read_csv
from discrete_reference import (
    continuous_samples, leading_truncation_amplitude, transfer_solution, truncation_phasor,
)
from spec import CASES, CONVERGENCE_STEPS, DRIVE, RATIO_RANGE, STEPS, TOL_CONTINUOUS_PC

FIELDS = (("pc", "pc_mmHg", "mmHg"), ("qin", "qin_ml_s", "mL/s"), ("qout", "qout_ml_s", "mL/s"))


def observed_order(coarse: float, fine: float, refinement: float = 2.0) -> float:
    return math.log(coarse / fine) / math.log(refinement)


def error_table(source: str, samples: dict[int, dict]) -> list[dict]:
    """samples[n][(case, side)][field] is the list of computed values."""
    table = []
    for case, beds in CASES.items():
        for side, bed in beds.items():
            for name, _, unit in FIELDS:
                previous = None
                for n in sorted(samples):
                    exact = [getattr(s, name) for s in continuous_samples(bed, DRIVE, n)]
                    got = samples[n][(case, side)][name]
                    error = max(abs(a - b) for a, b in zip(got, exact))
                    gain = {"pc": 1.0, "qin": 1.0 / bed.rp, "qout": 1.0 / bed.rd}[name]
                    row = {
                        "source": source, "case": case, "side": side, "quantity": name, "unit": unit,
                        "steps": n, "max_error": error,
                        "predicted_amplitude": gain * abs(truncation_phasor(bed, DRIVE, n)),
                        "leading_order_estimate": gain * leading_truncation_amplitude(bed, DRIVE, n),
                        "ratio": None, "order": None, "status": PASS,
                    }
                    if previous is not None:
                        row["ratio"] = previous / error
                        row["order"] = observed_order(previous, error)
                        if not RATIO_RANGE[0] <= row["ratio"] <= RATIO_RANGE[1]:
                            row["status"] = FAIL
                    if name == "pc" and n == STEPS and not error < TOL_CONTINUOUS_PC:
                        row["status"] = FAIL
                    table.append(row)
                    previous = error
    return table


def reference_samples(steps: tuple[int, ...]) -> dict[int, dict]:
    result: dict[int, dict] = {}
    for n in steps:
        result[n] = {}
        for case, beds in CASES.items():
            for side, bed in beds.items():
                states = transfer_solution(bed, DRIVE, n)
                result[n][(case, side)] = {f: [getattr(s, f) for s in states] for f, _, _ in FIELDS}
    return result


def primary_samples(steps: tuple[int, ...], root: Path) -> tuple[dict[int, dict], list[dict]]:
    """Generate, audit and load primary output at every resolution."""
    result: dict[int, dict] = {}
    audits = []
    with tempfile.TemporaryDirectory() as scratch:
        for n in steps:
            csv_path, summary_path = primary_driver.generate(Path(scratch) / str(n), n, root)
            audit = run_audit(csv_path, summary_path, n)
            audits.append({"steps": n, "verdict": audit["verdict"], "error_codes": audit["error_codes"],
                           "counts": audit["counts"], "csv_sha256": audit["inputs"]["csv"]["sha256"]})
            branches = read_csv(csv_path, n).branches
            result[n] = {key: {f: [r[c] for r in rows] for f, c, _ in FIELDS} for key, rows in branches.items()}
    return result, audits


def richardson(steps: int) -> list[dict]:
    """2 x_{h/2} - x_h cancels the O(h) term, so its error must fall like h^2."""
    rows = []
    for case, beds in CASES.items():
        for side, bed in beds.items():
            errors = []
            for n in (steps, 2 * steps):
                coarse, fine = transfer_solution(bed, DRIVE, n), transfer_solution(bed, DRIVE, 2 * n)
                exact = continuous_samples(bed, DRIVE, n)
                errors.append(max(abs(2 * fine[2 * k + 1].pc - coarse[k].pc - exact[k].pc) for k in range(n)))
            rows.append({"case": case, "side": side, "steps": [steps, 2 * steps], "errors_mmHg": errors,
                         "order": observed_order(*errors)})
    return rows


def render(result: dict) -> str:
    lines = ["# 时间步长收敛研究", "",
             f"结论：**{'通过' if result['verdict'] == PASS else '未通过'}**。步数 {', '.join(map(str, result['steps']))}。"
             "误差取步末与连续解析解的最大差。阶数 p = log2(E_N / E_2N)。", ""]
    titles = {"reference": "独立参考实现（验证本包自身）", "primary": "主求解器输出（黑箱驱动生成）"}
    for source, title in titles.items():
        rows = [r for r in result["table"] if r["source"] == source]
        if not rows:
            lines += [f"## {title}", "", "NOT_RUN：本次没有运行主求解器。", ""]
            continue
        lines += [f"## {title}", "", "| 工况 / 侧 | 量 | N | 最大误差 | 闭式预测 | 误差比 | 阶数 | 状态 |",
                  "|---|---|---:|---:|---:|---:|---:|---|"]
        for r in rows:
            ratio = "" if r["ratio"] is None else f"{r['ratio']:.4f}"
            order = "" if r["order"] is None else f"{r['order']:.4f}"
            lines.append(f"| {r['case']} / {r['side']} | {r['quantity']} ({r['unit']}) | {r['steps']} | {r['max_error']:.6f} "
                         f"| {r['predicted_amplitude']:.6f} | {ratio} | {order} | {r['status']} |")
        lines.append("")
    lines += ["## Richardson 外推", "", "外推消去一阶项，误差应按二阶下降。", "",
              "| 工况 / 侧 | N | 误差 (mmHg) | 阶数 |", "|---|---|---|---:|"]
    for r in result["richardson"]:
        lines.append(f"| {r['case']} / {r['side']} | {r['steps'][0]} → {r['steps'][1]} "
                     f"| {r['errors_mmHg'][0]:.3e} → {r['errors_mmHg'][1]:.3e} | {r['order']:.3f} |")
    lines += ["", f"240 步的压力阈值为 {TOL_CONTINUOUS_PC} mmHg。收敛只说明数值解趋近方程的解，不说明方程符合真实生理。"]
    return "\n".join(lines) + "\n"


def study(with_primary: bool, root: Path = primary_driver.DEFAULT_ROOT,
          steps: tuple[int, ...] = CONVERGENCE_STEPS) -> dict:
    table = error_table("reference", reference_samples(steps))
    audits: list[dict] = []
    if with_primary:
        samples, audits = primary_samples(steps, root)
        if all(len(samples[n]) == 4 for n in steps):
            table += error_table("primary", samples)
    extrapolation = richardson(60)
    ok = (all(r["status"] == PASS for r in table) and all(a["verdict"] == PASS for a in audits)
          and all(abs(r["order"] - 2) < 0.1 for r in extrapolation))
    return {"schema": "healthhub.claude.convergence.v1", "verdict": PASS if ok else FAIL,
            "steps": list(steps), "primary_steps_tested": [a["steps"] for a in audits],
            "primary_audits": audits, "table": table, "richardson": extrapolation}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Backward-Euler temporal convergence study.")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--with-primary", action="store_true", help="also test the primary solver as a black box")
    args = parser.parse_args(argv)
    try:
        prepare_output(args.out)
        result = study(args.with_primary)
    except (InputError, primary_driver.PrimaryUnavailable) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2
    write_json(args.out / "convergence.json", result)
    (args.out / "convergence.md").write_text(render(result), encoding="utf-8")
    print(f"{result['verdict']}: {len(result['table'])} error rows, primary steps "
          f"{result['primary_steps_tested'] or 'not run'} -> {args.out}")
    return 0 if result["verdict"] == PASS else 1


if __name__ == "__main__":
    sys.exit(main())
