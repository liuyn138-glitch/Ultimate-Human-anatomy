"""R2 experiments: what can be learned about Rp, Rd and C, and when intervals mislead.

    python validation/bayes_study.py --out build/claude/r2-01

Every experiment states its acceptance rule. Data, noise and priors are synthetic.
Results describe the method in bayes.py, not a person.
"""

from __future__ import annotations

import argparse
import math
import os
import random
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from statistics import NormalDist

import regulation
from analytical_reference import periodic_state
from bayes import (
    FLAT, OMEGA, PRIOR, SIGMA, Marginal, Problem, expected, gains, importance, inverse, mode, quadrature, rate, reduce_samples, synthesize, theta_of,
    to_phi, to_theta, waveform,
)
from check import FAIL, PASS, prepare_output, write_json
from dataset import InputError
from discrete_reference import transfer_solution
from identifiability import analyse, equal_outflow_family
from spec import CASES, DRIVE, Bed, Drive

LEFT, SYM = CASES["left_rp_x2"]["L"], CASES["symmetric"]["L"]
NAMES = ("rp", "rd", "c")
NORMAL = NormalDist()
LEVELS = (0.5, 0.8, 0.95)
SEED = "healthhub-r2"  # fixed before the first run; never changed to obtain a result
GAIN_SD = 0.02         # assumed scale error of a pressure sensor
CORRELATION, CYCLES = 0.8, 4

# Data sets of the calibration study: how they are made and how they are analysed.
SCENARIOS: dict[str, dict] = {
    "流入": {"signals": ("qin",)},
    "流入与流出": {"signals": ("qin", "qout")},
    "流出与储血单元压力": {"signals": ("qout", "pc")},
    "仅流出": {"signals": ("qout",)},
    "噪声被低估一半": {"signals": ("qin",), "believed": 0.5},
    "噪声未知并一起估计": {"signals": ("qin",), "believed": 0.5, "noise": "estimated"},
    "相关噪声当作独立": {"signals": ("qin",), "noise": "estimated", "correlation": CORRELATION, "cycles": CYCLES},
    "相关噪声按残差修正": {"signals": ("qin",), "noise": "estimated", "correlation": CORRELATION, "cycles": CYCLES, "corrected": True},
    "压力刻度误差被忽略": {"signals": ("qin",), "true_gain": GAIN_SD},
    "压力刻度误差纳入模型": {"signals": ("qin",), "true_gain": GAIN_SD, "gain_sd": GAIN_SD},
}


def result(name: str, question: str, rule: str, ok: bool, **data: object) -> dict:
    return {"id": name, "question": question, "rule": rule, "status": PASS if ok else FAIL, **data}


def chi_square_tail(value: float, freedom: int) -> float:
    """Wilson-Hilferty approximation, adequate for ten or more degrees of freedom."""
    v = 2 / (9 * freedom)
    return 1 - NORMAL.cdf(((value / freedom) ** (1 / 3) - (1 - v)) / math.sqrt(v))


# --------------------------------------------------------------------------
# Correctness of the machinery
# --------------------------------------------------------------------------

def sufficiency() -> dict:
    rng, worst, model = random.Random(f"{SEED}/1"), 0.0, 0.0
    for signal in ("qin", "qout", "pc"):
        truth, n = PRIOR.draw(rng), 240
        bed = Bed(*map(math.exp, truth))
        attribute = {"qin": "qin", "qout": "qout", "pc": "x"}[signal]
        own = waveform(truth, signal, n)
        model = max(model, *(abs(y - getattr(periodic_state(bed, DRIVE, (k + 1) / n), attribute)) for k, y in enumerate(own)))
        samples = [y + rng.gauss(0, SIGMA[signal]) for y in own * 3]
        reduced = reduce_samples(signal, samples, n, SIGMA[signal])
        direct, short = [], []
        for _ in range(20):
            theta = PRIOR.draw(rng)
            curve = waveform(theta, signal, n)
            direct.append(math.fsum((y - curve[k % n]) ** 2 for k, y in enumerate(samples)))
            g0, g1 = gains(to_phi(theta), signal, rate())
            short.append(reduced.squares(DRIVE.mean * g0, DRIVE.amplitude * g1))
        worst = max(worst, *(abs(a / b - 1) for a, b in zip(direct, short)))
    return result("R2-1", "压缩成均值与一次谐波后是否丢失信息", "平方和与逐点计算的相对差小于 1e-10，波形与独立解析解相差小于 1e-10", worst < 1e-10 and model < 1e-10,
                  largest_relative_difference=worst, largest_waveform_difference=model)


def two_methods(draws: int = 20000) -> dict:
    rows, ok = [], True
    for signals in (("qin",), ("qin", "qout"), ("qout", "pc"), ("qout",)):
        p = Problem(synthesize(theta_of(LEFT), signals, random.Random(f"{SEED}/2/{signals}")))
        sample = importance(p, draws, random.Random(f"{SEED}/2b/{signals}"))
        # Ridges are straight in phi only, so outflow alone is compared there.
        plane, names = ("phi", ("ln R", "ln tau", "ln Rp/Rd")) if signals == ("qout",) else ("theta", ("ln Rp", "ln Rd", "ln C"))
        for axis, name in enumerate(names):
            f = (lambda v, i=axis: v[i]) if plane == "phi" else (lambda v, i=axis: to_theta(v)[i])
            grid = quadrature(p, axis, plane)
            (m0, s0), (m1, s1) = grid.moments(), sample.moments(f)
            gap = max(abs(grid.below(m0 + k * s0) - sample.below(f, m0 + k * s0)) for k in (-1.645, 0.0, 1.645))
            row = {"signals": signals, "coordinate": name, "mean": m0, "sd": s0, "mean_shift_in_sd": (m1 - m0) / s0, "sd_ratio": s1 / s0,
                   "largest_probability_difference": gap, "effective_draws": sample.effective}
            ok &= abs(row["mean_shift_in_sd"]) < 0.03 and abs(row["sd_ratio"] - 1) < 0.03 and gap < 0.015
            rows.append(row)
    return result("R2-2", "两种互不共用算法的后验是否一致", "均值差小于 0.03 个标准差，标准差之比偏离小于 3%，分位概率差小于 0.015", ok, rows=rows)


# --------------------------------------------------------------------------
# Calibration
# --------------------------------------------------------------------------

def replicate(job: tuple[str, int, int, int]) -> list[tuple[tuple[float, ...], float]]:
    """Posterior probability below the truth for ln Rp, ln Rd, ln C, and the sample quality."""
    name, start, stop, draws = job
    s, rows = SCENARIOS[name], []
    for i in range(start, stop):
        rng = random.Random(f"{SEED}/{name}/{i}")
        truth = PRIOR.draw(rng)
        gain = math.exp(rng.gauss(0.0, s["true_gain"])) if "true_gain" in s else 1.0
        believed = {k: v * s.get("believed", 1.0) for k, v in SIGMA.items()}
        data = synthesize(truth, s["signals"], rng, assumed=believed, correlation=s.get("correlation", 0.0), cycles=s.get("cycles", 1), drive_gain=gain)
        inflation = max(1.0, (1 + data[0].lag) / (1 - data[0].lag)) if s.get("corrected") else 1.0
        sample = importance(Problem(data, noise=s.get("noise", "known"), gain_sd=s.get("gain_sd", 0.0), inflation=inflation), draws, rng)
        thetas = [to_theta(v) for v in sample.draws]
        rows.append((tuple(math.fsum(w for t, w in zip(thetas, sample.weights) if t[k] <= truth[k]) for k in range(3)), sample.effective))
    return rows


def calibrate(names: list[str], count: int, draws: int, workers: int) -> dict[str, dict]:
    jobs = [(name, i, min(i + 50, count), draws) for name in names for i in range(0, count, 50)]
    if workers > 1:
        with ProcessPoolExecutor(workers) as pool:
            parts = list(pool.map(replicate, jobs))
    else:
        parts = [replicate(j) for j in jobs]
    collected: dict[str, list] = {name: [] for name in names}
    for (name, *_), part in zip(jobs, parts):
        collected[name] += part
    report = {}
    for name, rows in collected.items():
        entry = {"data_sets": len(rows), "smallest_effective_draws": min(e for _, e in rows), "coverage": {}, "uniformity_p": {}}
        for k, parameter in enumerate(NAMES):
            ranks = [r[k] for r, _ in rows]
            entry["coverage"][parameter] = {str(level): sum(abs(u - 0.5) <= level / 2 for u in ranks) / len(ranks) for level in LEVELS}
            bins = [0] * 20
            for u in ranks:
                bins[min(19, int(20 * u))] += 1
            mean = len(ranks) / 20
            entry["uniformity_p"][parameter] = chi_square_tail(math.fsum((b - mean) ** 2 / mean for b in bins), 19)
        report[name] = entry
    return report


def coverage(workers: int, count: int = 2000, draws: int = 1500) -> dict:
    table = calibrate(["流入", "流入与流出", "流出与储血单元压力", "仅流出"], count, draws, workers)
    ok = all(0.93 <= e["coverage"][k]["0.95"] <= 0.97 and e["uniformity_p"][k] > 0.001 for e in table.values() for k in NAMES)
    return result("R2-3", "95% 区间是否真的有 95% 的机会包含真值", "四种观测、三个参数的覆盖率都在 93%–97%，秩的均匀性检验 p > 0.001", ok, draws=draws, table=table)


def wrong_noise(workers: int, count: int = 1000, draws: int = 1000) -> dict:
    names = ["噪声被低估一半", "噪声未知并一起估计", "相关噪声当作独立", "相关噪声按残差修正"]
    table = calibrate(names, count, draws, workers)
    covered = lambda ratio: 2 * NORMAL.cdf(1.959964 / ratio) - 1
    # First-order autoregressive noise: power near the harmonic over the white level seen in the residuals.
    n, r = CYCLES * 240, CORRELATION
    level = (1 - r * r) / (1 - 2 * r * math.cos(2 * math.pi / 240) + r * r)
    predicted = {names[0]: covered(2.0), names[1]: 0.95, names[2]: covered(math.sqrt(level * (n - 3) / (n - 3 * level)))}
    ok = all(e["coverage"][k]["0.95"] > 0.9 for k in NAMES for e in [table[names[3]]])
    for name, p in predicted.items():
        ok &= all(abs(table[name]["coverage"][k]["0.95"] - p) < 4 * math.sqrt(p * (1 - p) / count) for k in NAMES)
        table[name]["predicted_coverage"] = p
    return result("R2-4", "噪声模型错了，区间会错多少", "前三种情形与理论覆盖率相差小于 4 个抽样标准误，按残差修正后高于 90%", ok, draws=draws, correlation=r, cycles=CYCLES, table=table)


def wrong_pressure(workers: int, count: int = 1000, draws: int = 1000) -> dict:
    names = ["压力刻度误差被忽略", "压力刻度误差纳入模型"]
    table = calibrate(names, count, draws, workers)
    # A scale error is invisible in the fit: q(g D; Rp, Rd, C) = q(D; Rp/g, Rd/g, g C).
    theta, g = theta_of(LEFT), 1.05
    other = (theta[0] - math.log(g), theta[1] - math.log(g), theta[2] + math.log(g))
    same = max(abs(g * a - b) for a, b in zip(waveform(theta, "qin", 240), waveform(other, "qin", 240)))
    margin = 4 * math.sqrt(0.95 * 0.05 / count)
    ok = same < 1e-12 and all(table[names[0]]["coverage"][k]["0.95"] < 0.6 for k in ("rp", "rd")) and \
        all(abs(table[names[1]]["coverage"][k]["0.95"] - 0.95) < margin for k in NAMES)
    return result("R2-5", "压力传感器有 2% 的刻度误差会怎样", "忽略时 Rp 与 Rd 的覆盖率低于 60%，纳入模型后回到 95% ± 4 个标准误，且误差在波形上不可见（小于 1e-12）", ok,
                  draws=draws, gain_sd=GAIN_SD, waveform_difference=same, table=table)


# --------------------------------------------------------------------------
# What the data determine
# --------------------------------------------------------------------------

def prior_on_family(phi: tuple[float, ...]) -> Marginal:
    """Prior density of ln(Rp/Rd) given R and tau: a one-dimensional integral."""
    points = [phi[2] + 0.01 * k for k in range(-500, 501)]
    logs = [-0.5 * math.fsum(((t - m) / s) ** 2 for t, m, s in zip(to_theta((phi[0], phi[1], u)), PRIOR.mean, PRIOR.sd)) for u in points]
    top = max(logs)
    mass = [math.exp(x - top) for x in logs]
    total = math.fsum(mass)
    return Marginal(points, [m / total for m in mass])


def outflow_only() -> dict:
    theta = theta_of(LEFT)
    phi = to_phi(theta)
    rows = []
    for cycles in (1, 4, 16, 64):
        p = Problem(expected(theta, ("qout",), cycles))
        rows.append({"cycles": cycles, "sd_ln_r": quadrature(p, 0).moments()[1], "sd_ln_tau": quadrature(p, 1).moments()[1], "sd_ln_ratio": quadrature(p, 2).moments()[1]})
    p = Problem(expected(theta, ("qout",), 64))
    fitted, limit = quadrature(p, 2), prior_on_family(phi)
    (m0, s0), (m1, s1) = limit.moments(), fitted.moments()
    gap = max(abs(limit.below(m0 + k * s0) - fitted.below(m0 + k * s0)) for k in (-2, -1, 0, 1, 2))
    sample = importance(p, 20000, random.Random(f"{SEED}/6"))
    interval = lambda f: sample.quantiles(f, (0.025, 0.5, 0.975))
    amplitude = lambda signal: (lambda v: DRIVE.amplitude * abs(gains(v, signal, rate())[1]))
    clouds = {}
    for label, signals in (("outflow", ("qout",)), ("inflow", ("qin",))):
        one = importance(Problem(expected(theta, signals)), 4000, random.Random(f"{SEED}/6b/{signals}"))
        clouds[label] = [[math.exp(t) for t in to_theta(v)] for v in one.resample(240)]
    family = [to_phi(theta_of(b)) for b in equal_outflow_family(LEFT, (0.107, 0.15, 0.25, 0.5))]
    straight = max(abs(f[i] - phi[i]) for f in family for i in (0, 1))
    slopes = [math.log(rows[0][k] / rows[-1][k]) / math.log(64) for k in ("sd_ln_r", "sd_ln_tau", "sd_ln_ratio")]
    ok = straight < 1e-12 and abs(slopes[0] - 0.5) < 0.01 and abs(slopes[1] - 0.5) < 0.01 and abs(slopes[2]) < 0.01 and gap < 0.01
    return result("R2-6", "只测流出时，后验是否沿等价族展开", "R 与 τ 的不确定度按周期数的 -1/2 次方下降（误差 0.01），Rp/Rd 的不确定度不变，并等于先验沿等价族的条件分布（概率差小于 0.01）", ok,
                  rows=rows, decay_exponents=dict(zip(("r", "tau", "ratio"), slopes)), family_offset=straight, difference_from_prior_on_family=gap,
                  intervals_at_64_cycles={"rp": [math.exp(x) for x in interval(lambda v: to_theta(v)[0])], "rd": [math.exp(x) for x in interval(lambda v: to_theta(v)[1])],
                                          "c": [math.exp(x) for x in interval(lambda v: to_theta(v)[2])], "outflow_amplitude_ml_s": interval(amplitude("qout")),
                                          "inflow_amplitude_ml_s": interval(amplitude("qin"))}, posterior_draws_one_cycle=clouds)


def precision(count: int = 2000) -> dict:
    theta, bounds, ok = theta_of(LEFT), [], True
    for label, signals in (("流入", ("qin",)), ("流入与流出", ("qin", "qout")), ("流出与储血单元压力", ("qout", "pc"))):
        p = Problem(expected(theta, signals), prior=FLAT)
        sd = [100 * quadrature(p, i, "theta").moments()[1] for i in range(3)]
        bound = analyse(LEFT, signals)["relative_standard_error_percent"]
        ok &= all(abs(a / b - 1) < 0.03 for a, b in zip(sd, bound))
        bounds.append({"signals": label, "posterior_sd_percent": sd, "cramer_rao_percent": bound})
    estimates = [to_theta(mode(Problem(synthesize(theta, ("qin",), random.Random(f"{SEED}/7/{i}"))))[0]) for i in range(count)]
    means = [math.fsum(e[k] for e in estimates) / count for k in range(3)]
    spread = [100 * math.sqrt(math.fsum((e[k] - means[k]) ** 2 for e in estimates) / (count - 1)) for k in range(3)]
    ok &= all(abs(a / b - 1) < 4 / math.sqrt(2 * count) for a, b in zip(spread, bounds[0]["cramer_rao_percent"]))
    sweep = []
    for sigma in (0.1, 0.3, 1.0, 3.0):
        sample = importance(Problem(expected(theta, ("qin",), noise={"qin": sigma})), 4000, random.Random(f"{SEED}/7b/{sigma}"))
        sweep.append({"noise_ml_s": sigma, "sd_percent": [100 * sample.moments(lambda v, k=k: to_theta(v)[k])[1] for k in range(3)]})
    return result("R2-7", "可达到的精度是多少，C 的误差是否约为 Rp 的三倍", "弱先验下后验标准差与 Cramér–Rao 下界相差小于 3%，重复试验的离散度相差小于 4 个标准误", ok,
                  bounds=bounds, repeated_estimates=count, spread_percent=spread, ratio_c_to_rp=spread[2] / spread[0], noise_sweep=sweep, prior_sd_percent=[100 * s for s in PRIOR.sd])


# --------------------------------------------------------------------------
# Model and discretisation error
# --------------------------------------------------------------------------

def regulated_truth(seconds: int = 120, n: int = 240) -> dict:
    """Data from the R1 bed, analysed with constant resistances."""
    reg, observations, rows = regulation.DEFAULT, [], []
    for level in (90.0, 110.0):
        drive = Drive(mean=level)
        x, q = regulation.steady(SYM, reg, level)
        trace = regulation.simulate(SYM, reg, drive.dp, 1 / n, seconds * n, (x, reg.myogenic(x)[0], reg.feedback(q)[0]), 0.5)
        clean = reduce_samples("qin", trace.qin[-n:], n, SIGMA["qin"], drive_mean=level)
        observations.append(clean)
        p = Problem((clean,), prior=FLAT)
        v, covariance = mode(p)
        effective = SYM.rd * math.fsum(math.exp(a + b) for a, b in zip(trace.m[-n:], trace.w[-n:])) / n
        rows.append({"mean_drive_mmHg": level, "estimated": dict(zip(NAMES, map(math.exp, to_theta(v)))), "effective_rd": effective,
                     "misfit": math.fsum(r * r for r in p.residuals(v)) + clean.rss / SIGMA["qin"] ** 2, "sd_ln_rd": _sd_theta(v, covariance)[1]})
    joint = Problem(tuple(observations), prior=FLAT)
    v, _ = mode(joint)
    misfit = math.fsum(r * r for r in joint.residuals(v)) + math.fsum(o.rss for o in observations) / SIGMA["qin"] ** 2
    shift = abs(math.log(rows[1]["estimated"]["rd"] / rows[0]["estimated"]["rd"])) / math.hypot(rows[0]["sd_ln_rd"], rows[1]["sd_ln_rd"])
    ok = all(r["misfit"] < 1 and abs(r["estimated"]["rd"] / r["effective_rd"] - 1) < 0.01 for r in rows) and misfit > 100 and shift > 4
    return result("R2-8", "真实系统有自身调节，却用恒定阻力去拟合，能否发现", "单一压力水平下失配（以噪声方差计）小于 1，得到的 Rd 与等效值相差小于 1%；两个压力水平联合拟合的失配大于 100，两次 Rd 相差超过 4 个标准差", ok,
                  rows=rows, joint_misfit=misfit, joint_degrees_of_freedom=2 * n - 3, rd_shift_in_sd=shift)


def _sd_theta(v: list[float], covariance: list[list[float]]) -> list[float]:
    step, slopes = 1e-6, []
    for j in range(3):
        up, down = list(v), list(v)
        up[j] += step
        down[j] -= step
        slopes.append([(a - b) / (2 * step) for a, b in zip(to_theta(up), to_theta(down))])
    return [math.sqrt(math.fsum(slopes[a][i] * covariance[a][b] * slopes[b][i] for a in range(3) for b in range(3))) for i in range(3)]


def numerical_error() -> dict:
    """Backward-Euler waveforms read with the exact model, and with the matching one."""
    theta, rows, matched = theta_of(LEFT), [], 0.0
    sd = _sd_theta(*mode(Problem(expected(theta, ("qin",)), prior=FLAT)))
    for n in (60, 120, 240, 480):
        clean = reduce_samples("qin", [s.qin for s in transfer_solution(LEFT, DRIVE, n)], n, SIGMA["qin"])
        bias = [a - b for a, b in zip(to_theta(mode(Problem((clean,), prior=FLAT))[0]), theta)]
        exact = [a - b for a, b in zip(to_theta(mode(Problem((clean,), prior=FLAT, s=rate(n)))[0]), theta)]
        matched = max(matched, *map(abs, exact))
        rows.append({"steps": n, "bias_percent": [100 * b for b in bias], "bias_in_sd_of_one_cycle": [b / s for b, s in zip(bias, sd)]})
    ratios = [a["bias_percent"][k] / b["bias_percent"][k] for a, b in zip(rows, rows[1:]) for k in (0, 2)]
    at240 = rows[2]["bias_in_sd_of_one_cycle"]
    ok = matched < 1e-7 and all(1.9 < r < 2.1 for r in ratios)
    return result("R2-9", "求解器的离散误差会不会被当成参数差异", "用同一离散格式反演时偏差小于 1e-7；用精确模型反演时 Rp 与 C 的偏差随步数加倍减半（比值 1.9–2.1）", ok,
                  rows=rows, matched_bias=matched, halving_ratios=ratios, cycles_until_bias_equals_sd={k: 1 / b ** 2 if b else None for k, b in zip(NAMES, at240)})


# --------------------------------------------------------------------------
# Global sensitivity
# --------------------------------------------------------------------------

OUTPUTS = {"平均流量": ("qin", 0), "流入脉动幅值": ("qin", 1), "流出脉动幅值": ("qout", 1), "平均储血单元压差": ("pc", 0)}


def outputs(theta: tuple[float, ...]) -> list[float]:
    phi = to_phi(theta)
    return [DRIVE.mean * gains(phi, s, rate())[0] if k == 0 else DRIVE.amplitude * abs(gains(phi, s, rate())[1]) for s, k in OUTPUTS.values()]


def sensitivity(count: int = 16384) -> dict:
    step, reach = 0.5, 6.5
    z = [step * k for k in range(-round(reach / step), round(reach / step) + 1)]
    weight = [math.exp(-0.5 * t * t) for t in z]
    weight = [w / math.fsum(weight) for w in weight]
    n, size = len(z), len(OUTPUTS)
    grid = [[[outputs(tuple(m + s * t for m, s, t in zip(PRIOR.mean, PRIOR.sd, (a, b, c)))) for c in z] for b in z] for a in z]
    rng = random.Random(f"{SEED}/10")
    first, second = ([PRIOR.draw(rng) for _ in range(count)] for _ in range(2))
    fa, fb = [outputs(t) for t in first], [outputs(t) for t in second]
    mixed = [[outputs(tuple(second[i][j] if j == k else first[i][j] for j in range(3))) for i in range(count)] for k in range(3)]
    rows, ok = [], True
    for o, name in enumerate(OUTPUTS):
        value = lambda index: grid[index[0]][index[1]][index[2]][o]
        cells = [(i, j, k) for i in range(n) for j in range(n) for k in range(n)]
        mean = math.fsum(weight[i] * weight[j] * weight[k] * value((i, j, k)) for i, j, k in cells)
        total = math.fsum(weight[i] * weight[j] * weight[k] * (value((i, j, k)) - mean) ** 2 for i, j, k in cells)
        main, overall = [], []
        for axis in range(3):
            others = [a for a in range(3) if a != axis]
            alone, rest = [0.0] * n, [[0.0] * n for _ in range(n)]
            for cell in cells:
                v = value(cell)
                alone[cell[axis]] += weight[cell[others[0]]] * weight[cell[others[1]]] * v
                rest[cell[others[0]]][cell[others[1]]] += weight[cell[axis]] * v
            main.append(math.fsum(w * (a - mean) ** 2 for w, a in zip(weight, alone)) / total)
            overall.append(1 - math.fsum(weight[a] * weight[b] * (rest[a][b] - mean) ** 2 for a in range(n) for b in range(n)) / total)
        centre = math.fsum(y[o] for y in fa + fb) / (2 * count)
        variance = math.fsum((y[o] - centre) ** 2 for y in fa + fb) / (2 * count)
        main_mc = [math.fsum((fb[i][o] - centre) * (mixed[k][i][o] - fa[i][o]) for i in range(count)) / count / variance for k in range(3)]
        overall_mc = [math.fsum((fa[i][o] - mixed[k][i][o]) ** 2 for i in range(count)) / (2 * count) / variance for k in range(3)]
        gap = max(abs(a - b) for a, b in zip(main + overall, main_mc + overall_mc))
        ok &= gap < 0.04 and math.fsum(main) <= 1 + 1e-12 and math.fsum(overall) >= 1 - 1e-12
        rows.append({"output": name, "mean": mean, "sd": math.sqrt(total), "first_order": main, "total": overall, "largest_difference_from_monte_carlo": gap})
    ok &= all(abs(r["total"][2]) < 1e-12 for r in (rows[0], rows[3]))
    return result("R2-10", "在先验范围内，哪个参数主导哪个输出", "求积与蒙特卡洛的 Sobol 指数相差小于 0.04，一阶指数之和不超过 1，C 对两个平均量的影响为零（小于 1e-12）", ok, samples=count, rows=rows)


# --------------------------------------------------------------------------
# Report
# --------------------------------------------------------------------------

def study(workers: int) -> dict:
    experiments = [sufficiency(), two_methods(), coverage(workers), wrong_noise(workers), wrong_pressure(workers), outflow_only(), precision(), regulated_truth(),
                   numerical_error(), sensitivity()]
    return {"schema": "healthhub.claude.bayes.v1", "synthetic": True, "seed": SEED, "assumed_noise": SIGMA, "prior": {"mean_ln": PRIOR.mean, "sd_ln": PRIOR.sd},
            "verdict": PASS if all(e["status"] == PASS for e in experiments) else FAIL, "experiments": experiments}


def figure(data: dict) -> str:
    by = {r["id"]: r for r in data["experiments"]}
    left, right, top, bottom = 56, 400, 62, 312
    px = lambda v: left + (right - left) * v / 10
    py = lambda v: bottom - (bottom - top) * (v - 0.05) / 0.25
    out = ['<text x="16" y="24" class="t">只测流出时，参数沿一条曲线都说得通</text>', '<text x="16" y="42" class="s">每点是一组与数据相符的参数。纵轴 C (mL/mmHg)</text>']
    for v in (0.05, 0.1, 0.15, 0.2, 0.25, 0.3):
        out.append(f'<line x1="{left}" x2="{right}" y1="{py(v):.1f}" y2="{py(v):.1f}" class="g"/><text x="{left - 8}" y="{py(v) + 4:.1f}" text-anchor="end" class="k">{v:g}</text>')
    out += [f'<text x="{px(v):.1f}" y="{bottom + 18}" text-anchor="middle" class="k">{v}</text>' for v in (0, 2, 4, 6, 8, 10)]
    out.append(f'<text x="{(left + right) / 2}" y="{bottom + 38}" text-anchor="middle" class="s">近端阻力 Rp (mmHg·s/mL)</text>')
    r, tau = LEFT.total_resistance, LEFT.tau
    curve = [(x / 20, tau * r / (x / 20 * (r - x / 20))) for x in range(20, 181)]
    out.append('<polyline fill="none" stroke="#9aa7ad" stroke-width="1.5" points="' + " ".join(f"{px(x):.1f},{py(y):.1f}" for x, y in curve if y <= 0.3) + '"/>')
    clouds = by["R2-6"]["posterior_draws_one_cycle"]
    out += [f'<circle cx="{px(a):.1f}" cy="{py(c):.1f}" r="3" fill="#257de0" fill-opacity=".55"/>' for a, _, c in clouds["outflow"] if a <= 10 and 0.05 <= c <= 0.3]
    out += [f'<circle cx="{px(a):.1f}" cy="{py(c):.1f}" r="3" fill="#f47230"/>' for a, _, c in clouds["inflow"]]
    x, y = px(LEFT.rp), py(LEFT.c)
    out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="9" fill="none" stroke="#f47230" stroke-width="2"/>')
    out.append(f'<path d="M{x:.1f} {y - 10:.1f}V{y - 60:.1f}" stroke="#526269" fill="none"/><text x="{x - 14:.1f}" y="{y - 68:.1f}" class="l">改测流入：只剩这一小簇</text>')
    out.append(f'<circle cx="{px(3.45):.1f}" cy="{py(0.262) - 4:.1f}" r="4" fill="#257de0"/><text x="{px(3.45) + 10:.1f}" y="{py(0.262):.1f}" class="l">只测流出</text>')

    x0, x1 = 628, 868
    qx = lambda v: x0 + (x1 - x0) * v / 100
    out += ['<text x="472" y="24" class="t">95% 区间实际包含真值的比例</text>', '<text x="472" y="42" class="s">三个参数中最低的一个。竖线为应有的 95%</text>']
    for v in (0, 25, 50, 75, 100):
        out.append(f'<line x1="{qx(v):.1f}" x2="{qx(v):.1f}" y1="{top}" y2="{bottom}" class="g"/><text x="{qx(v):.1f}" y="{bottom + 18}" text-anchor="middle" class="k">{v}%</text>')
    out.append(f'<line x1="{qx(95):.1f}" x2="{qx(95):.1f}" y1="{top}" y2="{bottom}" stroke="#16252b" stroke-width="1.5"/>')
    table = [(name, min(e["coverage"][k]["0.95"] for k in NAMES)) for i in ("R2-3", "R2-4", "R2-5") for name, e in by[i]["table"].items()]
    for i, (name, value) in enumerate(table):
        y = top + 13 + i * (bottom - top - 26) / (len(table) - 1)
        out.append(f'<text x="{x0 - 12}" y="{y + 4:.1f}" text-anchor="end" class="l">{name}</text><circle cx="{qx(100 * value):.1f}" cy="{y:.1f}" r="5" fill="#526269" stroke="#fff" stroke-width="2"/>'
                   f'<text x="{qx(100 * value) - 11:.1f}" y="{y + 4:.1f}" text-anchor="end" class="k">{100 * value:.1f}</text>')
    return "\n".join(['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 920 372" width="920" height="372" role="img" aria-label="只测流出时的参数后验，以及不同假设下 95% 区间的实际覆盖率，合成数据">',
                      '<style>text{font-family:"PingFang SC","Microsoft YaHei","Noto Sans CJK SC","WenQuanYi Zen Hei",sans-serif;fill:#16252b}.t{font-size:15px;font-weight:600}.s,.k{font-size:12px;fill:#526269}.l{font-size:12.5px}.g{stroke:#e4e9ea}</style>',
                      '<rect width="920" height="372" fill="#fff"/>', *out, "</svg>"]) + "\n"


def render(data: dict) -> str:
    lines = ["# R2 实验结果", "", f"结论：**{'通过' if data['verdict'] == PASS else '未通过'}**。数据、噪声与先验都是合成的，结果只描述方法。", "",
             "| 编号 | 问题 | 判据 | 结果 |", "|---|---|---|---|"]
    lines += [f"| {r['id']} | {r['question']} | {r['rule']} | {r['status']} |" for r in data["experiments"]]
    lines += ["", "## 95% 区间的实际覆盖率", "", "| 情形 | 数据集 | Rp | Rd | C |", "|---|---:|---:|---:|---:|"]
    for r in data["experiments"]:
        for name, e in r.get("table", {}).items():
            lines.append(f"| {name} | {e['data_sets']} | " + " | ".join(f"{100 * e['coverage'][k]['0.95']:.1f}%" for k in NAMES) + " |")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="R2 parameter estimation experiments.")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=min(4, os.cpu_count() or 1))
    args = parser.parse_args(argv)
    try:
        prepare_output(args.out)
    except InputError as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2
    data = study(max(1, args.workers))
    (args.out / "r2.svg").write_text(figure(data), encoding="utf-8")
    (args.out / "r2.md").write_text(render(data), encoding="utf-8")
    write_json(args.out / "r2.json", data)
    for r in data["experiments"]:
        print(f"{r['status']} {r['id']}")
    print(data["verdict"])
    return 0 if data["verdict"] == PASS else 1


if __name__ == "__main__":
    sys.exit(main())
