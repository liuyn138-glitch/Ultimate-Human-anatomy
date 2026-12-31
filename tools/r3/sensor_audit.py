"""Check retained sensor estimates via travelling waves and trigonometric sums, without the fitter."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import numpy as np

EXAMPLES = Path(__file__).resolve().parents[2]/"examples/r3"
RUNIT = 133.322387415e6


def read(path):
    return json.loads(path.read_bytes())


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def response(parameters, cfg, hertz, amplitude, phase, layout):
    """Work in SI. A forward wave and a reflected wave set by the complex outlet load."""
    rp, rd, cap, lag, speed, lag2 = np.asarray(parameters, float).T
    s = 2j*np.pi*hertz
    a = np.pi*cfg["rd_m"]**2
    attenuation = 2*np.pi*(cfg["zeta"]+2)*cfg["mu_Pa_s"]/(a*cfg["rho"])
    length = cfg["L_m"]
    if hertz == 0:
        pipe = attenuation*cfg["rho"]*length/a
        inlet = terminal = amplitude*RUNIT/((rp+rd)*RUNIT+pipe)
    else:
        impedance = cfg["rho"]*speed/a*np.sqrt((s+attenuation)/s)
        outgoing = np.exp(-np.sqrt(s*(s+attenuation))*length/speed)
        load = RUNIT*(rp+rd/(1+s*rd*cap))
        reflection = (load-impedance)/(load+impedance)
        scale = RUNIT*amplitude*np.exp(1j*phase)/impedance/(1+reflection*outgoing**2)
        inlet = scale*(1-reflection*outgoing**2)
        terminal = scale*(1-reflection)*outgoing
    recordings = [inlet*np.exp(-s*lag/1000)]
    if layout != "inlet":
        recordings.append((terminal if layout == "inlet_terminal" else inlet)*np.exp(-s*lag2/1000))
    return np.stack(recordings, axis=-1)


def errors(params, row, cfg, noise):
    """Each residual is a prediction at fitted parameters minus a signal at the original truth."""
    pipe = cfg["renal"]
    first, second, held = pipe["pressure_drive_mmHg"]
    waves = [(0, pipe["pd_mmHg"]-pipe["pv_mmHg"], 0), first]
    if row["second_mmHg"]:
        waves.append((second[0], row["second_mmHg"], second[2]))
    rate = row["hz"]
    sigma = cfg["clock"]["noise_q_ml_s"]
    t = np.arange(rate)/rate
    cost = np.zeros(len(params))
    for f, strength, initial in waves:
        v = response(params, pipe, f, strength, initial, row["layout"])
        expected = response([row["truth"]], pipe, f, strength, initial, row["layout"])
        if f:
            basis = 2*np.pi*f*t
            measured = 2*(noise @ np.sin(basis)+1j*(noise @ np.cos(basis)))/rate
        else:
            measured = noise.mean(axis=-1)
        delta = v-expected-measured
        cost += np.sum(abs(delta)**2, axis=1)*rate/((2 if f else 1)*sigma**2)
    require(held[0] == cfg["clock"]["holdout_Hz"] and held[0] not in {f for f, *_ in waves}, "held out")
    y = response(params, pipe, *held, row["layout"])
    y0 = response([row["truth"]], pipe, *held, row["layout"])
    return cost, np.linalg.norm(y-y0, axis=1)/np.linalg.norm(y0)


def verify_fit(fits, noise, row, cfg, plan):
    mask = np.array([bool(r["ok"]) for r in fits])
    subset = [v for v in fits if v["ok"]]
    if not subset:
        return 0, None, None
    estimates = np.asarray([r["values"] for r in subset])
    require(np.isfinite(estimates).all() and np.all(estimates >= np.array(plan["lower"])-1e-12)
            and np.all(estimates <= np.array(plan["upper"])+1e-12), "parameter bounds")
    if not row["unknown_speed"]:
        require(np.all(estimates[:, 4] == cfg["renal"]["c_d_m_s"]), "changed fixed speed")
    if not row["separate"]:
        require(np.array_equal(estimates[:, 5], estimates[:, 3]), "changed shared delay")
    cost, held = errors(estimates, row, cfg, noise[mask])
    objective_err = float(max(abs(cost-[v["cost"] for v in subset])))
    held_err = float(max(abs(held-[v["holdout_relative"] for v in subset])))
    # Recalculation tolerances for two mathematically equivalent floating-point operations.
    require(objective_err < 1e-8 and held_err < 1e-10, "cost or held-out residual")
    return len(subset), objective_err, held_err


def run(directory):
    study = read(EXAMPLES/"sensors.json")
    cfg = read(EXAMPLES/"study.json")
    report = read(directory/"sensors.json")
    clock = cfg["clock"]
    random = np.random.Generator(np.random.PCG64(study["seed"]))
    noises = {r: random.standard_normal((clock["repeat"], 2, r))*clock["noise_q_ml_s"]
              for r in clock["rates_Hz"]}
    summary = {}
    for row in report["rows"]:
        if row["rank"] < row["n"]:
            require(row["noisy"] is None and row["clean_fit"] is None, "deficient score")
            continue
        key = row["key"]
        require(key not in summary and Path(key).name == key and key not in (".", ".."), "bad identifier")
        raw = (directory/"individual"/(key+".json")).read_bytes()
        require(sha256(raw).hexdigest() == row["estimates_sha256"], "trial hash")
        fits = json.loads(raw)["trials"]
        noise = noises[row["hz"]][:, :1 if row["layout"] == "inlet" else 2]
        require(len(fits) == len(noise) and sha256(noise.astype("<f8").tobytes()).hexdigest() ==
                row["noise_sha256"], "paired noise")
        n, loss, held = verify_fit(fits, noise, row, cfg, study)
        nc, lc, hc = verify_fit([row["clean_fit"]], np.zeros_like(noise[:1]), row, cfg, study)
        require(n == row["noisy"]["successful"], "trial success count")
        summary[key] = dict(successful=n, failed=len(fits)-n, clean=nc,
                            max_cost_difference=loss, max_holdout_difference=held,
                            clean_cost_difference=lc, clean_holdout_difference=hc)
    require(len(summary)+report["deficient"] == len(report["rows"]) == 46 and
            sum(r["successful"]+r["failed"] for r in summary.values()) == report["trials"], "scope")
    return dict(scope="recompute at accepted parameters only, no claim of global optimality",
                method="complex incident/reflected amplitudes and direct trigonometric sums",
                checked_noisy=sum(r["successful"] for r in summary.values()),
                checked_clean=sum(r["clean"] for r in summary.values()),
                max_cost_difference=max(r[t] for r in summary.values() for t in (
                    "max_cost_difference", "clean_cost_difference") if r[t] is not None),
                max_holdout_difference=max(r[t] for r in summary.values() for t in (
                    "max_holdout_difference", "clean_holdout_difference") if r[t] is not None),
                results=summary)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sensors", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    result = run(args.sensors)
    with args.out.open("x", encoding="utf-8", newline="\n") as f:
        json.dump(result, f, allow_nan=False, sort_keys=True, indent=2)
        f.write("\n")
    print({k: v for k, v in result.items() if k != "results"})
