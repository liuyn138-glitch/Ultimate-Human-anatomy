"""Independent numerical checks of the published R1 synthetic study. No validation imports."""
import argparse
import cmath
import hashlib
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT/"reports/claude/results/r1.json"
PIN = "a8d2d91aac089bc2a564e0dcc5431b818f85d1e061776e8d15d320c8ce88eb4b"


def ensure(condition, message):
    if not condition:
        raise ValueError(message)


def bisect(f, a, b):
    ensure(f(a) <= 0 <= f(b), "not bracketed")
    for _ in range(65):
        c = (a+b)*0.5
        if c == a or c == b:
            break
        if f(c) < 0:
            a = c
        else:
            b = c
    return (a+b)*0.5


def flows(dp, rp, gm=.5, gw=1.5):
    """For the default parameters use q directly, eliminating x = D - Rp*q."""
    ensure(math.isfinite(dp+rp) and dp > 0 and rp > 0, "positive finite drive and resistance required")

    def error(q):
        x = dp - rp*q
        m = .7 * math.tanh(gm*(x-72)/50.4)
        w = .5 * math.tanh(gw*(q-9)/4.5)
        return 8*q*math.exp(m+w) - x
    return bisect(error, 0., dp/rp)


def fold():
    """Global first fold, for the specific R1-10 pressure-only family."""
    a, k = 3., .25
    # G(u) = [1 + exp(a*tanh(u))/k]*cosh(u)^2 - a*u, u = G*(x/72 - 1)/a.
    u = bisect(lambda u: math.sinh(2*u) + a*math.tanh((a*math.tanh(u)-math.log(k))/2), -2., 2.)
    g = (1+math.exp(a*math.tanh(u))/k)*math.cosh(u)**2 - a*u
    x = 72*(1+a*u/g)
    q = x/8*math.exp(-a*math.tanh(u))
    return dict(gain=g, x_mmHg=x, dp_mmHg=x+2*q, flow_ml_s=q)


def first_boundary():
    """Solve the frequency response phase condition, not a complex grid search."""
    def transfer(w):
        s = 1j*w
        return (1+8*s) * (1+(.125-.0625/(1+2*s))/(.5+.12*s))
    omega = bisect(lambda w: 10*w+cmath.phase(transfer(w))-math.pi, 0., math.pi/10)
    omega_delay = bisect(lambda w: abs(transfer(w))-1.5, 0., .5)
    return dict(gain=abs(transfer(omega)), period_s=2*math.pi/omega,
                delay_s=(math.pi-cmath.phase(transfer(omega_delay)))/omega_delay)


def pulse(rp, steps=240, seconds=300):
    """Scalar backward Euler with exponential resistance, positive integer lag.
    Pressure is solved by Picard iteration, without the reference Newton solver.
    """
    ensure(rp in (2,4) and type(steps) is int and steps >= 60 and type(seconds) is int and seconds >= 12,
           "only the published synthetic beds, at least 60 steps/s and at least 12 s")
    lag = 10*steps
    flow = [9.] * lag
    x, m, w = 72., 0., 0.
    drive = [90+15*math.sin(math.tau*(i+1)/steps) for i in range(steps)]
    cdt = .12*steps
    max_residual = 0.
    end = []
    previous = []
    for i in range(steps*seconds):
        d = drive[i % steps]
        w = (8*steps*w + .5*math.tanh((flow[i%lag]-9)/3))/(8*steps+1)
        y = x
        for _ in range(25):
            m_next = (2*steps*m + .7*math.tanh((y-72)/100.8))/(2*steps+1)
            conductance = .125*math.exp(-m_next-w)
            z = (cdt*x + d/rp)/(cdt+1/rp+conductance)
            if abs(z-y) < 1e-13:
                break
            y = z
        else:
            raise ArithmeticError("implicit step failed")
        q = z*conductance
        residual = abs((d-z)/rp-q-cdt*(z-x))
        max_residual = max(max_residual, residual)
        flow[i%lag] = q
        x, m = z, m_next
        if i >= steps*(seconds-1):
            end.append(q)
        elif i >= steps*(seconds-2):
            previous.append(q)
    return dict(mean_ml_s=math.fsum(end)/steps, peak_to_peak_ml_s=max(end)-min(end),
                max_abs_mass_residual_ml_s=max_residual,
                mean_drift_ml_s=abs(math.fsum(end)-math.fsum(previous))/steps,
                max_phase_drift_ml_s=max(abs(a-b) for a,b in zip(end,previous,strict=True)))


def compare(a, b, path=""):
    if type(a) != type(b):
        raise ValueError("different types "+path)
    if isinstance(a, dict):
        ensure(a.keys() == b.keys(), "different keys "+path)
        for k in a:
            yield from compare(a[k], b[k], path+"/"+k)
    elif isinstance(a, list):
        for i, (x,y) in enumerate(zip(a, b, strict=True)):
            yield from compare(x, y, path+"/"+str(i))
    elif type(a) in (float, int):
        ensure(math.isfinite(a) and math.isfinite(b), "nonfinite")
        yield abs(a-b), path
    else:
        ensure(a == b, "non-numeric difference "+path)


def audit(replay):
    raw = REFERENCE.read_bytes()
    ensure(hashlib.sha256(raw).hexdigest() == PIN, "review changed")
    study = json.loads(raw)
    ensure(study["synthetic"] is True and study["verdict"] == "PASS", "R1 status")
    data = {r["id"]: r for r in study["experiments"]}
    ensure(len(data)==11 and all(r["status"]=="PASS" for r in data.values()), "missing result")
    for suffix in ("svg", "md"):
        ensure(REFERENCE.with_suffix("."+suffix).read_text(encoding="utf-8") ==
               replay.with_suffix("."+suffix).read_text(encoding="utf-8"), "derived study mismatch")
    diff = list(compare(study, json.loads(replay.read_bytes())))
    ensure(max(diff)[0] < 1e-6, "inspect unexpected replay difference")
    dp = bisect(lambda d: flows(d, 4)+flows(d, 2)-18, 70., 120.)
    steady = [flows(90, r) for r in (4, 2)]
    total = [flows(dp, r) for r in (4, 2)]
    target = data["R1-5"]["rows"][1]
    direct = [data["R1-4"]["rows"][-1]["left_ml_s"], data["R1-4"]["right_ml_s"],
              target["left_ml_s"], target["right_ml_s"], target["dp_mmHg"]]
    ensure(max(abs(a-b) for a,b in zip(steady+total+[dp], direct,strict=True)) < 1e-10, "steady split")
    critical = first_boundary()
    record = data["R1-8"]
    ensure(abs(critical["gain"]-record["critical_gain"]) < 1e-9 and
           abs(critical["period_s"]-record["critical_period_s"]) < 1e-9 and
           abs(critical["delay_s"]-record["longest_stable_delay_s"]) < .01, "linearization")
    fold_result = fold()
    fold_result["grid_minus_exact"] = data["R1-10"]["monotone_limit_gain"] - fold_result["gain"]
    ensure(abs(fold_result["grid_minus_exact"]) < 1e-4, "fold")
    lc = data["R1-9"]
    # Explicitly check both halvings. The original automatic verdict only
    # compared the finest result to RK4 and checked the subcritical residual.
    lc_errors = {key:max(abs(a[key]/b[key]-1) for a,b in zip(lc["rows"], lc["rows"][1:]+[lc["rk4"]],strict=True))
                 for key in ("peak_to_peak_ml_s","period_s")}
    ensure(max(lc_errors.values()) < .001, "limit-cycle refinement")
    pulses = {}
    for name,rp in (("symmetric",2),("left_rp_x2",4)):
        result = pulse(rp)
        record = next(r for r in data["R1-11"]["rows"] if r["case"]==name and r["regulation"]=="on")
        ensure(abs(result["mean_ml_s"]-record["mean_ml_s"]) < 1e-9 and
               abs(result["peak_to_peak_ml_s"]-record["pulse_ml_s"]) < 1e-9 and
               result["max_phase_drift_ml_s"] < 1e-6 and result["max_abs_mass_residual_ml_s"] < 1e-9, "pulse")
        pulses[name]=result
    return dict(schema="healthhub.codex.r1.review.v1", synthetic=True, source_sha256=PIN,
                fields=len(diff), fields_different=sum(d>0 for d,_ in diff),
                max_replay_abs_difference=max(diff)[0], max_difference_field=max(diff)[1],
                fixed_dp_90_LR_ml_s=steady, fixed_total_18_LR_ml_s=total, common_dp_mmHg=dp,
                symmetric_linear_boundary=critical, pressure_only_fold=fold_result,
                max_limit_cycle_relative_differences=lc_errors, pulse_300s_240_steps_per_s=pulses)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--replay", type=Path, required=True, help="local rerun of R1, path to r1.json")
    p.add_argument("--out", type=Path, required=True)
    opt = p.parse_args()
    result = audit(opt.replay)
    with opt.out.open("x",encoding="utf-8",newline="\n") as out:
        json.dump(result, out, indent=2, sort_keys=True, allow_nan=False)
        out.write("\n")
    print("R1 synthetic reference and independent checks agree.")
