"""Research prototype: which measurements determine Rp, Rd and C?

    python validation/identifiability.py --out build/claude/identifiability-01

For a known sinusoidal pressure drive every periodic waveform is described by
three real numbers: its mean and its complex first harmonic. The Jacobian of
those numbers with respect to log(Rp, Rd, C) shows by its rank which parameters
are locally identifiable, and the Cramer-Rao bound gives the best standard error
that any unbiased estimator can reach. Measurement noise is an assumption, not
data; no physiological claim follows from this file.
"""

from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

from analytical_reference import steady_flow, steady_x, transfer_qin, transfer_qout, transfer_x
from check import prepare_output, write_json
from dataset import InputError
from spec import CASES, DRIVE, Bed

NOISE = {"flow": 0.1, "pressure": 1.0}  # assumed standard deviation per sample, mL/s and mmHg
SAMPLES = 240
SETS = {
    "平均流入": ("mean_q",),
    "流出波形": ("qout",),
    "流入波形": ("qin",),
    "储血单元压力波形": ("pc",),
    "流入与流出波形": ("qin", "qout"),
    "流出波形与储血单元压力": ("qout", "pc"),
    "流入波形与储血单元压力": ("qin", "pc"),
}


def features(bed: Bed, signal: str) -> list[float]:
    """Noise-whitened mean and harmonic components of one observed signal."""
    if signal == "mean_q":
        return [steady_flow(bed, DRIVE.mean) * math.sqrt(SAMPLES) / NOISE["flow"]]
    mean, response, sigma = {
        "qin": (steady_flow(bed, DRIVE.mean), transfer_qin, NOISE["flow"]),
        "qout": (steady_flow(bed, DRIVE.mean), transfer_qout, NOISE["flow"]),
        "pc": (steady_x(bed, DRIVE.mean), transfer_x, NOISE["pressure"]),
    }[signal]
    phasor = DRIVE.amplitude * response(bed, DRIVE.omega)
    weight = math.sqrt(SAMPLES / 2) / sigma
    return [mean * math.sqrt(SAMPLES) / sigma, phasor.real * weight, phasor.imag * weight]


def jacobian(bed: Bed, signals: tuple[str, ...], step: float = 1e-5) -> list[list[float]]:
    """Derivatives with respect to log-parameters (central differences)."""
    columns = []
    for name in ("rp", "rd", "c"):
        base = {"rp": bed.rp, "rd": bed.rd, "c": bed.c}
        up, down = dict(base), dict(base)
        up[name] *= math.exp(step)
        down[name] *= math.exp(-step)
        high = [v for s in signals for v in features(Bed(**up), s)]
        low = [v for s in signals for v in features(Bed(**down), s)]
        columns.append([(a - b) / (2 * step) for a, b in zip(high, low)])
    return [list(row) for row in zip(*columns)]


def eigen(matrix: list[list[float]]) -> tuple[list[float], list[list[float]]]:
    """Eigenvalues (ascending) and eigenvectors of a small symmetric matrix (Jacobi)."""
    n = len(matrix)
    a = [row[:] for row in matrix]
    v = [[float(i == j) for j in range(n)] for i in range(n)]
    for _ in range(100):
        p, q = max(((i, j) for i in range(n) for j in range(i + 1, n)), key=lambda ij: abs(a[ij[0]][ij[1]]))
        if abs(a[p][q]) <= 1e-15 * max(abs(a[i][i]) for i in range(n)):
            break
        theta = 0.5 * math.atan2(2 * a[p][q], a[q][q] - a[p][p])
        c, s = math.cos(theta), math.sin(theta)
        for k in range(n):
            a[k][p], a[k][q] = c * a[k][p] - s * a[k][q], s * a[k][p] + c * a[k][q]
        for k in range(n):
            a[p][k], a[q][k] = c * a[p][k] - s * a[q][k], s * a[p][k] + c * a[q][k]
        for k in range(n):
            v[k][p], v[k][q] = c * v[k][p] - s * v[k][q], s * v[k][p] + c * v[k][q]
    order = sorted(range(n), key=lambda i: a[i][i])
    return [a[i][i] for i in order], [[v[k][i] for k in range(n)] for i in order]


def analyse(bed: Bed, signals: tuple[str, ...]) -> dict:
    j = jacobian(bed, signals)
    information = [[math.fsum(row[a] * row[b] for row in j) for b in range(3)] for a in range(3)]
    values, vectors = eigen(information)
    rank = sum(v > 1e-9 * values[-1] for v in values)
    errors = None
    if rank == 3:  # relative standard error of each parameter, in percent
        errors = [100 * math.sqrt(math.fsum(vectors[i][k] ** 2 / values[i] for i in range(3))) for k in range(3)]
    return {"rank": rank, "relative_standard_error_percent": errors,
            "unidentifiable_direction_log": vectors[0] if rank < 3 else None}


def equal_outflow_family(bed: Bed, compliances: tuple[float, ...]) -> list[Bed]:
    """Different beds with exactly the same outflow waveform.

    Outflow depends only on R = Rp + Rd and tau = C Rp Rd / R. For any C with
    4 tau / (C R) <= 1, Rp and Rd are the roots of z^2 - R z + tau R / C.
    """
    r, tau = bed.total_resistance, bed.tau
    result = []
    for c in compliances:
        discriminant = r * r - 4 * tau * r / c
        if discriminant < 0:
            continue
        root = math.sqrt(discriminant)
        result.append(Bed((r - root) / 2, (r + root) / 2, c))
    return result


def study() -> dict:
    bed = CASES["left_rp_x2"]["L"]
    family = equal_outflow_family(bed, (0.107, 0.12, 0.15, 0.25, 0.5))
    reference = transfer_qout(bed, DRIVE.omega)
    return {
        "schema": "healthhub.claude.identifiability.v1", "bed": {"rp": bed.rp, "rd": bed.rd, "c": bed.c},
        "assumed_noise": NOISE, "samples": SAMPLES,
        "sets": {name: analyse(bed, signals) for name, signals in SETS.items()},
        "equal_outflow_family": [
            {"rp": b.rp, "rd": b.rd, "c": b.c, "mean_flow_ml_s": steady_flow(b, DRIVE.mean),
             "outflow_response_difference": abs(transfer_qout(b, DRIVE.omega) - reference),
             "inflow_amplitude_ml_s": DRIVE.amplitude * abs(transfer_qin(b, DRIVE.omega))} for b in family],
    }


def render(result: dict) -> str:
    bed = result["bed"]
    lines = ["# 参数可辨识性原型", "",
             f"基准支路 Rp={bed['rp']:g}，Rd={bed['rd']:g}，C={bed['c']:g}。驱动压已知，一个周期 {result['samples']} 个样本，"
             f"假设独立高斯噪声：流量 {result['assumed_noise']['flow']} mL/s，压力 {result['assumed_noise']['pressure']} mmHg。噪声水平是假设。", "",
             "| 观测 | 可辨识的参数组合数 | Rp 误差 (%) | Rd 误差 (%) | C 误差 (%) |", "|---|---:|---:|---:|---:|"]
    for name, r in result["sets"].items():
        e = r["relative_standard_error_percent"]
        cells = [f"{v:.2f}" for v in e] if e else ["无法单独确定"] * 3
        lines.append(f"| {name} | {r['rank']} / 3 | {' | '.join(cells)} |")
    lines += ["", "误差为 Cramér–Rao 下界，即任何无偏估计所能达到的最小相对标准误。", "", "## 流出波形完全相同的不同参数", "",
              "| Rp | Rd | C | 平均流量 (mL/s) | 流出响应之差 | 流入脉动幅值 (mL/s) |", "|---:|---:|---:|---:|---:|---:|"]
    for f in result["equal_outflow_family"]:
        lines.append(f"| {f['rp']:.4f} | {f['rd']:.4f} | {f['c']:g} | {f['mean_flow_ml_s']:.4f} "
                     f"| {f['outflow_response_difference']:.1e} | {f['inflow_amplitude_ml_s']:.3f} |")
    lines += ["", "这些参数组的静脉回流波形逐点相同，流入波形不同。单独的流出只能确定 R 与 τ，单独的储血单元压力只能确定 Rd/R 与 τ。"
              "流入波形可以单独确定三个参数，流出与储血单元压力联合也可以。"]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Local identifiability of the RCR parameters.")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        prepare_output(args.out)
    except InputError as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2
    result = study()
    write_json(args.out / "identifiability.json", result)
    (args.out / "identifiability.md").write_text(render(result), encoding="utf-8")
    print("; ".join(f"{name}: rank {r['rank']}" for name, r in result["sets"].items()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
