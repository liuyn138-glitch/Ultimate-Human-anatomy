"""Two independent 3-element Windkessels with a common prescribed pressure.
All example values are synthetic. SI variants must convert explicitly.
"""
import csv
import json
import math
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass(frozen=True)
class Bed:
    rp: float = 2.0     # mmHg s / mL
    rd: float = 8.0     # mmHg s / mL
    c: float = 0.12     # mL / mmHg

    def __post_init__(self):
        if not all(math.isfinite(x) and x > 0 for x in (self.rp, self.rd, self.c)):
            raise ValueError("R and C must be finite and positive")


CASES = {"symmetric": (Bed(), Bed()), "left_rp_x2": (Bed(rp=4), Bed())}
FIELDS = ["case", "side", "step", "time_s", "pa_mmHg", "pv_mmHg",
          "pc_mmHg", "qin_ml_s", "qout_ml_s", "storage_ml_s", "balance_ml_s"]


def split(rl, rr, *, pressure=None, total=None):
    """Steady parallel branches. Supply exactly one driving condition."""
    if (pressure is None) == (total is None):
        raise ValueError("set exactly one boundary condition")
    if not all(math.isfinite(x) and x > 0 for x in (rl, rr)):
        raise ValueError("invalid branch resistance")
    dp = pressure if total is None else total / (1 / rl + 1 / rr)
    if not math.isfinite(dp):
        raise ValueError("invalid driving pressure")
    return dp / rl, dp / rr


def cycle(bed, n=240, mean=90., amplitude=15., period=1., pv=5.):
    """Backward Euler, exactly periodic initial value for the discrete scheme.
    n unique end-of-step samples on (0,T]. Outputs are tidily ordered by step.
    """
    if not isinstance(n, int) or not 4 <= n <= 1000000:
        raise ValueError("invalid steps per cycle")
    if period <= 0 or not all(math.isfinite(x) for x in (mean, amplitude, period, pv)):
        raise ValueError("invalid pressure/period")
    dt = period / n
    rp, rd, c = bed.rp, bed.rd, bed.c
    k = dt / c
    mu = k * (1 / rp + 1 / rd)
    a = 1 / (1 + mu)
    if not 0 < a < 1:
        raise ValueError("ill-conditioned parameters")
    pressure = [mean + amplitude * math.sin(math.tau * i / n) for i in range(1, n+1)]
    # For relaxation times longer than the period, evolve departures from
    # equilibrium. This avoids differencing two nearly identical O(1)
    # pressures in storage. Use the unrounded step ratio for log(a).
    slow = n * mu < 1.
    center = mean if slow else 0.
    equilibrium = (mean / (rp + rd)) * rd if slow else 0.
    log_a = -math.log1p(mu) if slow else math.log(a)
    # y = Pc - Pv - equilibrium. One cycle is y -> a**n*y + b.
    b = 0.
    for dp in pressure:
        b = a * (b + k * (dp - center) / rp)
    start = b / (-math.expm1(n * log_a))
    y = start
    rows = []
    for i, dp in enumerate(pressure, 1):
        prev, y = y, a * (y + k * (dp - center) / rp)
        x = equilibrium + y
        qi = (dp - x) / rp
        qo = x / rd
        storage = c * (y - prev) / dt
        rows.append(dict(step=i, time_s=i*dt, pa_mmHg=pv+dp, pv_mmHg=pv,
                         pc_mmHg=pv+x, qin_ml_s=qi, qout_ml_s=qo,
                         storage_ml_s=storage, balance_ml_s=qi-qo-storage))
    avg = lambda key: math.fsum(row[key] for row in rows) / n
    stats = dict(bed=asdict(bed), mean_in=avg("qin_ml_s"), mean_out=avg("qout_ml_s"),
                 analytical_mean=mean/(rp+rd), periodic_error_mmHg=abs(y-start),
                 max_abs_balance_ml_s=max(abs(r["balance_ml_s"]) for r in rows))
    return rows, stats


def simulate(out, n=240):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    info = dict(schema="healthhub.rcr.v1", synthetic=True, steps=n, period_s=1,
                pv_mmHg=5, mean_dp_mmHg=90, amplitude_mmHg=15,
                scheme="backward_euler/discrete_periodic", cases={})
    with (out/"renal.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS, lineterminator="\n")
        writer.writeheader()
        for name, beds in CASES.items():
            info["cases"][name] = {}
            for side, bed in zip(("L", "R"), beds):
                rows, s = cycle(bed,n=n)
                if max(s["max_abs_balance_ml_s"], s["periodic_error_mmHg"],
                       abs(s["mean_in"] - s["analytical_mean"]),
                       abs(s["mean_out"] - s["analytical_mean"])) > 1e-9:
                    raise ArithmeticError(f"numerical check failed for {name}/{side}")
                info["cases"][name][side] = s
                for r in rows:
                    writer.writerow({"case":name,"side":side,**r})
    (out/"summary.json").write_text(json.dumps(info,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    return info
