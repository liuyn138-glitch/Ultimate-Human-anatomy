"""Synthetic tests against the continuous harmonic solution and discrete invariants."""
import cmath
import csv
import math
from pathlib import Path

from .atlas import RENAL, write_json
from .renal import Bed, CASES, cycle, split

UNITS = {"rp": "mmHg s/mL", "rd": "mmHg s/mL", "c": "mL/mmHg",
         "pressure": "mmHg", "time": "s", "flow": "mL/s"}


def checked_bed(parameters, units):
    if units != UNITS:
        raise ValueError("convert units explicitly before solving")
    return Bed(**parameters)


def discrete_step(frame, n):
    if not isinstance(frame, int) or not 1 <= frame <= 31 or n < 30 or n % 30:
        raise ValueError("30 equispaced samples and one closing key required")
    return (frame - 1) * n // 30 % n or n


def flow_color(q):
    if not math.isfinite(q):
        raise ValueError("nonfinite flow")
    u = min(1., max(0., q/18))
    return (0.04+0.88*u, 0.30+0.35*u, 0.68-0.51*u, 1.)


def bindings():
    records = []
    for fma, (role, ids) in RENAL.items():
        side = role[-1] if role.endswith(("_L", "_R")) else None
        field = ("qout_ml_s" if "vein" in role else "qin_ml_s") if side else None
        for fj in ids:
            records.append(dict(fma=fma, fj=fj, role=role, side=side, field=field))
    return records


def validate_wave(out):
    # Check order, including time and case. Never silently sort or impute a missing sample.
    from .renal import FIELDS
    with (Path(out)/"renal.csv").open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        if reader.fieldnames != FIELDS:
            raise ValueError("units or column mismatch")
        data = list(reader)
    n, rem = divmod(len(data), 4)
    if rem or not n or n % 30:
        raise ValueError("incomplete cycle")
    offset = 0
    wave = {}
    for case, beds in CASES.items():
        for side, bed in zip("LR", beds):
            batch = data[offset:offset+n]
            rows, _ = cycle(bed, n)
            for row, ref in zip(batch, rows):
                if (row["case"], row["side"]) != (case, side) or None in row:
                    raise ValueError("wrong case/side")
                if not all(math.isclose(float(row[k]), v, abs_tol=1.e-10, rel_tol=0)
                           for k, v in ref.items()):
                    raise ValueError("invalid time, pressure or flow")
            if case == "left_rp_x2":
                wave[side] = batch
            offset += n
    return wave


def measure(bed, n, amp=15., pv=5.):
    """Return pressure and flow errors vs exact periodic transfer function."""
    rows, s = cycle(bed, n, amplitude=amp, pv=pv)
    rp, rd, c = bed.rp, bed.rd, bed.c
    h = rd / (rp+rd + 1j*math.tau*c*rp*rd)
    def exact(t):
        return pv + 90*rd/(rp+rd) + (amp*h*cmath.exp(1j*math.tau*t)).imag
    errors = [abs(r["pc_mmHg"]-exact(r["time_s"])) for r in rows]
    previous = rows[-1]["pc_mmHg"]
    defects = []
    for r in rows:
        defects.append(r["qin_ml_s"]-r["qout_ml_s"]-c*n*(r["pc_mmHg"]-previous))
        previous = r["pc_mmHg"]
    s.update(steps=n, amplitude_mmHg=amp, pv_mmHg=pv,
             t0_pc_mmHg=rows[-1]["pc_mmHg"], t0_exact_mmHg=exact(0),
             max_pressure_error_mmHg=max(errors), rms_pressure_error_mmHg=math.sqrt(
                 math.fsum(x*x for x in errors)/n),
             max_qin_error_ml_s=max(errors)/rp, max_qout_error_ml_s=max(errors)/rd,
             cyclic_balance_ml_s=max(map(abs, defects)),
             net_volume_ml=math.fsum(r["qin_ml_s"]-r["qout_ml_s"] for r in rows)/n,
             inlet_range_ml_s=[f(r["qin_ml_s"] for r in rows) for f in (min, max)],
             outlet_range_ml_s=[f(r["qout_ml_s"] for r in rows) for f in (min, max)])
    if max(s["cyclic_balance_ml_s"], s["max_abs_balance_ml_s"], s["periodic_error_mmHg"],
           abs(s["mean_in"]-s["analytical_mean"]), abs(s["mean_out"]-s["analytical_mean"]),
           abs(s["net_volume_ml"])) >= 1.e-9:
        raise ArithmeticError("cycle regression")
    return rows, s


def curves(wave, path):
    """One shared physical scale for the four traces, including the t=0 closure."""
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="1100" height="570" viewBox="0 0 1100 570">',
           '<rect width="1100" height="570" fill="#f7fafb"/>',
           '<g font-family="Segoe UI, sans-serif" fill="#153549">',
           '<text x="64" y="52" font-size="28" font-weight="bold">Bilateral renal flow  /  left Rp × 2</text>',
           '<text x="64" y="84" font-size="17">Synthetic RCR    ·    240 steps    ·    prescribed pressure    ·    mL/s</text>']
    for j in range(7):
        y = 470 - j*56
        svg += [f'<path stroke="#d6e2e6" d="M100 {y}H1020"/>',
                f'<text x="82" y="{y+6}" text-anchor="end">{j*3}</text>']
    for j in range(6):
        svg.append(f'<text x="{100+j*184}" y="501" text-anchor="middle">{j/5:.1f} s</text>')
    for i, (side, key, color) in enumerate([("L","qin","#b44938"), ("L","qout","#b44938"),
                                          ("R","qin","#146d85"), ("R","qout","#146d85")]):
        seq = wave[side]
        pts = " ".join(f'{100+920*j/len(seq):.2f},{470-float(r[key+"_ml_s"])*56/3:.2f}'
                       for j, r in enumerate([seq[-1]]+seq))
        dash = 'stroke-dasharray="9 6"' if key == "qout" else ""
        x = 107+i*230
        svg += [f'<polyline points="{pts}" fill="none" stroke="{color}" stroke-width="3" {dash}/>',
                f'<path stroke="{color}" stroke-width="3" d="M{x} 540h42" {dash}/>',
                f'<text x="{x+54}" y="546">{side} · {key}</text>']
    path.write_text("\n".join(svg+['</g></svg>'])+'\n', encoding="utf-8")


def experiment(out):
    out = Path(out)
    wave = validate_wave(out)
    curves(wave, out/"renal.svg")
    results = {}
    all_cases = {**CASES, "swapped": tuple(reversed(CASES["left_rp_x2"])),
                 "constant": CASES["left_rp_x2"], "shift_plus_11": CASES["left_rp_x2"]}
    for name, beds in all_cases.items():
        results[name] = {}
        for side, bed in zip("LR", beds):
            rows, stats = measure(bed, 240, 0. if name == "constant" else 15.,
                                  16. if name == "shift_plus_11" else 5.)
            if name == "constant" and stats["max_pressure_error_mmHg"] > 1e-9:
                raise ArithmeticError("DC mismatch")
            if name in ("swapped", "shift_plus_11"):
                target = ({"L": "R", "R": "L"}[side] if name == "swapped" else side)
                gap = max(abs(r[k]-float(w[k])) for r,w in zip(rows, wave[target])
                          for k in ("qin_ml_s", "qout_ml_s"))
                stats["max_invariance_error_ml_s"] = gap
                if gap > 1.e-9:
                    raise ArithmeticError("swap/pressure shift")
            results[name][side] = stats
    convergence = {}
    for side, bed in zip("LR", CASES["left_rp_x2"]):
        previous = None
        convergence[side] = []
        for n in (60, 120, 240, 480):
            _, s = measure(bed, n)
            err = s["max_pressure_error_mmHg"]
            if previous is not None:
                s["error_ratio"] = previous/err
                s["observed_order"] = math.log2(previous/err)
                if not 1.9 < previous/err < 2.1:
                    raise ArithmeticError("step refinement")
            if n == 240 and err >= .08:
                raise ArithmeticError("harmonic pressure error")
            previous = err
            convergence[side].append(s)
    steady = {name: {"dp_90": split(rl, 10, pressure=90),
                     "total_18": split(rl, 10, total=18)}
              for name, rl in [("symmetric", 10), ("left_rp_x2", 12)]}
    write_json(out/"experiments.json", dict(schema="healthhub.experiments.v1",
               synthetic=True, units=UNITS, cases=results, refinements=convergence,
               steady_LR_ml_s=steady))
    write_json(out/"bindings.json", dict(case="left_rp_x2", synthetic=True,
               fps=30, period_s=1, clip_ml_s=[0,18], items=bindings(),
               steps=[discrete_step(i, len(wave["L"])) for i in range(1,31)]))
