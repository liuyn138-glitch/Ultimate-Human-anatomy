"""Synthetic pressure-phase control. No animal records or refitting on held-out flow."""
import argparse
from hashlib import sha256
from pathlib import Path
import sys

import numpy as np

from hh.r5a import (CFG, CHANNELS, CONFIG_HASH, ROOT, Unavailable, encode, no_network,
                    require, strict_load)
from hh.r5a.analysis import Lock, compare_locks, evaluate, forecast, invalid
from hh.r5a.fit import N, validate_matrix
from hh.r5a.score import norm, score
from hh.r5a.synthetic import state_solution
from .exchange import Table, export

PLAN = "52e1599ed63669bfd0ea6ab937227db706661f97"
DIGEST = "1c27de36af8763b8e4d21900d5812f376f5d7a4b76f2b43c983e518798c0729c"
RAW = (ROOT/"examples/r5a/phase-control.json").read_bytes()
require(sha256(RAW).hexdigest() == DIGEST, "phase-control design changed")
DESIGN = strict_load(RAW)
require(DESIGN["common_config_sha256"] == CONFIG_HASH, "wrong primary protocol")
PERIOD = DESIGN["period_s"]
K = np.arange(1, N+1)
METHODS = ("R", "RCR", "template", "free", "phase_reference")


def jobs():
    return [(name, fraction, seed) for name in DESIGN["amplitude"]
            for fraction in DESIGN["noise_fraction"] for seed in DESIGN["seeds"]]


def generate(name, fraction, seed):
    """Solve one reference beat. Repeat that same shape with phase and optional scale."""
    n = DESIGN["beats"]
    rng = np.random.default_rng(seed)
    phase = rng.standard_normal(n)*(2*np.pi*DESIGN["jitter_sd_ms"]*.001/PERIOD)
    a = 1.+DESIGN["amplitude"][name]*np.tanh(rng.standard_normal(n))
    factor = a[:, None]*np.exp(-1j*phase[:, None]*K)
    base = np.r_[80., (10./K)*np.exp(.4j*K)][None, :]
    p = np.column_stack((np.full(n, base[0, 0]), factor*base[:, 1:]))
    q = {}
    for ch, c in zip(CHANNELS, CFG["synthetic"]["truth"], strict=True):
        ref = state_solution(base, [PERIOD], c["rp"], c["rd"], c["c"])[0]
        z = (rng.standard_normal((n, N))+1j*rng.standard_normal((n, N)))/np.sqrt(2)
        ac = factor*ref[1:]+fraction*abs(ref[1:])*z
        q[ch] = np.column_stack((np.full(n, ref[0]), ac))
    return p, q


def rotations(p):
    x = validate_matrix(p, "phase pressure")[:, 1]
    require(np.all(abs(x) > 0.), "undefined fundamental phase")
    unit = x/abs(x)
    return np.column_stack((np.ones(len(x)), unit[:, None]**K))


def reference(p_train, q_train, p_test):
    """Dephase each training beat before averaging. Test-time phase is the only feature."""
    train, test = rotations(p_train), rotations(p_test)
    y = validate_matrix(q_train, "phase training flow")
    require(train.shape == y.shape, "unmatched training beats")
    b = (train.conj()*y).mean(axis=0)
    return test*b


def fit_pair(p, q):
    n = len(p)//2
    locked = {}
    for ch in CHANNELS:
        approved = forecast(p[:n], q[ch][:n], p[n:], PERIOD, models=("RCR",))
        approved.verify()
        pred = dict(approved.predictions, phase_reference=reference(p[:n], q[ch][:n], p[n:]))
        locked[ch] = Lock.seal(approved.model, pred)
    return locked


def diagnose(p, q):
    n = len(p)//2
    locked = fit_pair(p, q)
    fake = {ch: y.copy() for ch, y in q.items()}
    for y in fake.values():
        y[n:] = 1.5-2.*y[n:]
    leak = compare_locks(locked, fit_pair(p, fake))
    post = {ch: y[n:] for ch, y in q.items()}
    base = evaluate(locked, post, {}, intervals=False)
    if base["status"] != "OK":
        return dict(status="FAILED", reason="joint scoring unavailable", value=None, evidence=base)
    undo = rotations(p[n:]).conj()
    results = {}
    for ch in CHANNELS:
        lock, row = locked[ch], base["channels"][ch]
        tr = row["training"]
        mask = lock.model.mask
        truth = post[ch]*undo
        methods = {}
        for name in METHODS:
            raw = row["scores"][name]["values"]
            aligned = lock.predictions[name]*undo
            rec = score(aligned, truth, lock.model.template, mask)
            v = rec["values"]
            require(np.isclose(raw["E"], v["E"], atol=1.e-13, rtol=1.e-12), "phase broke energy invariance")
            methods[name] = dict(E=raw["E"], S_c=raw["S_c"], S_delta=raw["S_delta"],
                                 aligned_S_c=v["S_c"])
        fg = lock.predictions["free"][:, 1:][:, mask]
        pg = lock.predictions["phase_reference"][:, 1:][:, mask]
        detail = row["scores"]["RCR"]
        results[ch] = dict(scores=methods, tracking=detail["tracking"],
                           mismatch_q95=detail["controls"]["blocks"]["S_c"]["q95"],
                           kept=int(mask.sum()), excluded=[r for r in tr["harmonics"] if not r["keep"]],
                           predictions_sha256=tr["predictions_sha256"], parameters_sha256=tr["parameters_sha256"],
                           free_minus_phase_relative=norm(fg-pg)/norm(fg), fit=tr["models"]["RCR"])
        lock.verify()
    mean = {}
    for m in METHODS:
        mean[m] = {}
        for key in results[CHANNELS[0]]["scores"][m]:
            vals = [results[ch]["scores"][m][key] for ch in CHANNELS]
            mean[m][key] = None if None in vals else sum(vals)/2.
    gap = mean["RCR"]["E"]-mean["phase_reference"]["E"]
    return dict(status="OK", channels=results, leakage=leak, scores=mean,
                direction=base["equal"]["direction"], tracking=base["equal"]["tracking"],
                E_RCR_minus_phase=gap)


def trial(name, noise, seed):
    try:
        values = diagnose(*generate(name, noise, seed))
    except Unavailable as exc:
        values = dict(**invalid(exc), value=None)
    if values["status"] == "OK":
        strict = values["direction"]["strict"] and noise != 0
        values.update(analytic_tie=noise == 0, strict_excluding_tie=strict,
                      joint=strict and values["tracking"] is True)
    return dict(condition=name, noise_fraction=noise, seed=seed, **values)


def summary(rows):
    expected = set(jobs())
    actual = {(r["condition"], r["noise_fraction"], r["seed"]) for r in rows}
    require(len(rows) == len(expected) and actual == expected, "phase-control coverage")
    result = []
    for name in DESIGN["amplitude"]:
        for noise in DESIGN["noise_fraction"]:
            block = [r for r in rows if r["condition"] == name and r["noise_fraction"] == noise]
            batch = [r for r in block if r["status"] == "OK"]

            def stats(fn):
                usable = [v for v in map(fn, batch) if v is not None]
                return dict(n=len(usable), median=float(np.median(usable)) if usable else None,
                            min=min(usable, default=None), max=max(usable, default=None))

            ms = {m: stats(lambda r: r["scores"][m]["E"]) for m in METHODS}
            result.append(dict(condition=name, noise_fraction=noise, planned=len(block), scored=len(batch),
                               joint=sum(r["joint"] for r in batch),
                               strict=sum(r["strict_excluding_tie"] for r in batch),
                               tracking=sum(r["tracking"] is True for r in batch), E=ms,
                               E_RCR_minus_phase=stats(lambda r: r["E_RCR_minus_phase"]),
                               D=stats(lambda r: r["direction"]["D"]),
                               S_c=stats(lambda r: r["scores"]["RCR"]["S_c"]),
                               S_delta=stats(lambda r: r["scores"]["RCR"]["S_delta"]),
                               aligned_S_c=stats(lambda r: r["scores"]["RCR"]["aligned_S_c"])))
    return result


def long_rows(runs):
    t = Table("synthetic")
    for r in runs:
        group = "phase_"+r["condition"]
        split = "noise_%g_seed_%d" % (r["noise_fraction"], r["seed"])
        if r["status"] != "OK":
            t.add(group, split, "equal", "RCR", "E", None, "1", r["status"], r["reason"])
            continue
        for ch in (*CHANNELS, "equal"):
            row = r if ch == "equal" else r["channels"][ch]
            for m, metrics in row["scores"].items():
                for key, val in metrics.items():
                    t.add(group, split, ch, m, key, val, "1", "OK" if val is not None else "UNAVAILABLE",
                          "" if val is not None else "zero or degenerate denominator")
            if ch != "equal":
                for k in ("kept", "free_minus_phase_relative", "mismatch_q95"):
                    t.add(group, split, ch, "diagnostic", k, row[k])
        for k in ("strict_excluding_tie", "analytic_tie", "joint", "tracking", "E_RCR_minus_phase"):
            t.add(group, split, "equal", "RCR", k, r[k], "1", "OK" if r[k] is not None else "UNAVAILABLE",
                  "" if r[k] is not None else "tracking undefined")
        for k in ("D", "strict", "engineering"):
            t.add(group, split, "equal", "RCR", k, r["direction"][k])
    return t.rows


def outputs():
    runs = [trial(*job) for job in jobs()]
    report = dict(schema="healthhub.r5a.phase_study.v1", source_kind="synthetic",
                  config_sha256=CONFIG_HASH, supplementary_sha256=DIGEST, exploratory=True,
                  study_commit=PLAN, summary=summary(runs), trials=runs)
    data, csv = export(long_rows(runs))
    return {"phase-control.json": encode(report), "phase-control-metrics.json": data,
            "phase-control-metrics.csv": csv}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    folder = parser.parse_args().out
    folder.mkdir(parents=True, exist_ok=False)
    sys.addaudithook(no_network)
    for name, raw in outputs().items():
        with (folder/name).open("xb") as f:
            f.write(raw)
    report = strict_load((folder/"phase-control.json").read_bytes())
    for row in report["summary"]:
        print(row["condition"], row["noise_fraction"], row["scored"], row["joint"])
    require(all(x["planned"] == x["scored"] for x in report["summary"]), "incomplete study")
