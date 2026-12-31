"""Seed-paired one-factor experiments. All optimizer starts are kept."""
from concurrent.futures import ProcessPoolExecutor
from itertools import groupby
import sys

import numpy as np

from hh.r5a import CFG, Unavailable, no_network
from hh.r5a.analysis import forecast, invalid
from hh.r5a.score import score
from hh.r5a.synthetic import challenge

S = CFG["synthetic"]
FACTORS = ("delay_ms", "pressure_zero_mmHg", "lowpass_hz", "clock_ppm", "noise_fraction", "hr_fraction")


def jobs():
    c = S["challenge"]
    return [(k, level, seed) for k in ("clean", *FACTORS) for level in ([0] if k == "clean" else c[k])
            for seed in range(c["seeds"])]


def one(job):
    key, level, repeat = job
    p, q, period, meta = challenge(key, level, repeat)
    n = len(p)//2
    out = dict(factor=key, level=level, seed=S["seed"]+100+repeat, channel="column 3",
               train=n, test=len(p)-n, **meta)
    try:
        obj = forecast(p[:n], q[:n], p[n:], period, models=("RCR", "delay"))
        obj.verify()
        tr = obj.model
        scores = {model: score(pred, q[n:], tr.template, tr.mask)
                  for model, pred in obj.predictions.items()}
        out.update(status="OK" if "RCR" in scores and "delay" in scores else "FAILED",
                   fit=obj.report(), scores=scores)
        if out["status"] == "FAILED":
            out["reason"] = "no finite converged start for one or more models"
    except Unavailable as exc:
        out.update(invalid(exc))
    return out


def run(workers):
    if workers == 1:
        return list(map(one, jobs()))
    with ProcessPoolExecutor(max_workers=workers, initializer=sys.addaudithook,
                             initargs=(no_network,)) as pool:
        return list(pool.map(one, jobs(), chunksize=2))


def describe(runs):
    """Report counts before quantiles. No inference across paired perturbations."""
    rows = []
    truth = S["truth"][0]
    for (key, level), trials in groupby(runs, key=lambda t: (t["factor"], t["level"])):
        batch = list(trials)
        for name in ("RCR", "delay"):
            accepted, failed_starts, total_starts, bound = [], 0, 0, 0
            for t in batch:
                fitted = t.get("fit", {}).get("models", {}).get(name, {})
                starts = fitted.get("starts", [])
                failed_starts += sum(not s["accepted"] for s in starts)
                total_starts += len(starts)
                if fitted.get("status") != "OK":
                    continue
                v = t["scores"][name]["values"]
                c = fitted["parameters"]
                bound += int(bool(starts[fitted["chosen"]]["active"]))
                accepted.append(dict(E=v["E"], S_c=v["S_c"], S_delta=v["S_delta"],
                                     gain=v["gain"], Rp_bias=c["Rp"]/truth["rp"]-1.,
                                     Rd_bias=c["Rd"]/truth["rd"]-1., C_bias=c["C"]/truth["c"]-1.,
                                     fitted_delay_ms=c["delay_ms"], rank=fitted["rank"]))
            row = dict(factor=key, level=level, model=name, trials=len(batch), valid=len(accepted),
                       chosen_at_bound=bound, failed_starts=failed_starts, total_starts=total_starts)
            for metric in ("E", "S_c", "S_delta", "gain", "Rp_bias", "Rd_bias", "C_bias",
                           "fitted_delay_ms", "rank"):
                values = [a[metric] for a in accepted if a[metric] is not None]
                row[metric+"_n"] = len(values)
                for desc, fn in (("min", min), ("median", np.median), ("max", max)):
                    row[metric+"_"+desc] = float(fn(values)) if values else None
            rows.append(row)
    return rows
