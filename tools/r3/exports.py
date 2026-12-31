"""Audit actual Chromium CSV downloads without importing the page generator or solver."""
import argparse
import csv
from hashlib import sha256
import json
from pathlib import Path

import numpy as np
from scipy.integrate import solve_ivp
from scipy.interpolate import RegularGridInterpolator, interp1d

CFG = Path(__file__).resolve().parents[2]/"examples/r3/study.json"
MMHG = 133.322387415


def read(path):
    return json.loads(path.read_bytes())


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def require(test, reason):
    if not test:
        raise ValueError(reason)


def exported(path):
    info = {}
    header = []
    with path.open(encoding="utf-8-sig", newline="") as stream:
        for row in stream:
            if not row.startswith("# "):
                header = row.strip().split(",")
                break
            key, value = row.strip()[2:].split("=", 1)
            require(key not in info, "duplicate CSV metadata")
            info[key] = value
        data = list(csv.reader(stream))
    require(header and data and len(set(header)) == len(header) and
            info.get("protocol_sha256") == digest(CFG) and info.get("schema") == "HealthHub.pulse.lab.v1"
            and all(len(row) == len(header) for row in data), "wrong protocol or CSV structure")
    return info, header, data


def error(a, b, limit, name):
    require(a.shape == b.shape and np.array_equal(np.isnan(a), np.isnan(b)), "missing data "+name)
    e = float(np.nanmax(abs(a-b)))
    require(e < limit and np.isfinite(e), f"{name} max abs {e} exceeds {limit}")
    return e


def pulse(path, raw, case, delta, count):
    """Independent bilinear interpolation, wall law, and high-accuracy ODE for the 0D reference."""
    meta, keys, entries = exported(path)
    data = np.array([[float(v) if v else np.nan for v in r] for r in entries])
    expected = ("frame t_s x_m p_Pa Q_m3_s A_m2 Q_observed_m3_s p_mmHg Q_mL_s A_mm2 "
                "Q_observed_mL_s p0D_in_Pa Q0D_in_m3_s pc0D_Pa pc1D_Pa Qd1D_m3_s").split()
    require(keys == expected and int(meta["positions"]) == count and meta["case"] == case and
            float(meta["Q_delay_ms"]) == delta and (meta["clock_enabled"] == "true") == bool(delta),
            "inconsistent channel or clock labels")
    folder = raw/(case+"-240-t1")
    record = read(folder/"record.json")
    model, load = record["tube"], record["load"]
    require((float(meta["Rp_Pa_s_m3"]), float(meta["Rd_Pa_s_m3"]), float(meta["C_m3_Pa"])) ==
            (load["rp"], load["rd"], load["cap"]), "inconsistent load metadata")
    with np.load(folder/"trace.npz", allow_pickle=False) as fd:
        trace, frames, indices, dt = fd["trace"], fd["frames"], fd["indices"], float(fd["dt_s"])
    require(sha256(trace.tobytes()).hexdigest() == meta["native_trace_sha256"] and
            int(meta["native_steps"]) == len(trace)-1 and float(meta["dt_s"]) == dt, "wrong source")
    times = np.arange(401)/8000
    tn = np.arange(len(trace))*dt
    x = np.linspace(0., model["length"], count)
    require(len(data) == len(times)*count, "sample coverage")
    d = data.reshape(len(times), count, -1)
    require(np.array_equal(d[:, :, 0], np.repeat(np.arange(401)[:, None], count, axis=1))
            and np.max(abs(d[:, :, 1]-times[:, None])) < 1e-15
            and np.max(abs(d[:, :, 2]-x)) < 1e-15, "frame/time/position")
    n = frames.shape[2]
    values = np.concatenate((trace[indices, :2, None], frames, trace[indices, 4:6, None]), axis=2)
    xx = np.r_[0., (np.arange(n)+.5)*model["length"]/n, model["length"]]
    fields = RegularGridInterpolator((tn[indices], xx), values.transpose(0, 2, 1))((times[:, None], x))
    reference = interp1d(tn, trace, axis=0)(times)
    fields[:, count//2, :] = reference[:, 2:4]
    a, q = fields.transpose(2, 0, 1)
    beta = 4*model["modulus"]*model["thickness"]/(3*model["radius"])
    p = model["pd"]+model["pe"]+beta*(np.sqrt(a/np.pi)/model["radius"]-1)
    lagged = interp1d(times, q, axis=0, bounds_error=False)(np.arange(401)/8000-delta/1000)
    # When a translated sample lands exactly on the last bin, specify it without FP ambiguity.
    k = (np.arange(len(times))-delta*8)
    for end in (0, len(times)-1):
        lagged[k == end] = q[end]
    def drive(t):
        return 3e-6*np.exp(-((t-.009)/.0035)**2)
    ode = solve_ivp(lambda t, y: (drive(t)-y/load["rd"])/load["cap"], (0., .05), [0.],
                    t_eval=times, method="DOP853", rtol=2e-13, atol=1e-13)
    require(ode.success, "independent 0D ODE")
    pc0 = ode.y[0]+load["pv"]
    grid = lambda v: np.broadcast_to(v[:, None], q.shape)
    refs = [p, q, a, lagged, p/MMHG, q*1e6, a*1e6, lagged*1e6,
            grid(pc0+load["rp"]*drive(times)), grid(drive(times)), grid(pc0), grid(reference[:, 6]),
            grid(reference[:, 8])]
    limits = [1e-8, 1e-17, 1e-16, 1e-17, 1e-10, 1e-11, 1e-10, 1e-11, 1e-8, 1e-17, 1e-8, 1e-8, 1e-17]
    errors = {keys[i]: error(d[:, :, i], ref, cutoff, keys[i])
              for i, (ref, cutoff) in enumerate(zip(refs, limits, strict=True), 3)}
    physics = np.delete(d, [6, 10], axis=2).copy()
    return dict(rows=len(data), clock_ms=delta, max_abs=errors,
                missing_observations=int(np.isnan(d[:, :, 6]).sum()),
                physics_sha256=sha256(physics.tobytes()).hexdigest(),
                field_sha256=meta["field_sha256"])


def check_browser(audit):
    require(audit["schema"] == "healthhub.pulse.offline.v1" and
            len(audit["tests"]) == len(set(audit["tests"])) == 14 and
            len(audit["layouts"]) == 16, "incomplete browser coverage")
    required = ("file protocol", "clock affects", "first and last frame", "three separately",
                "time-position crosshair", "spatial probe", "negative fractional", "guide, 3 cycles",
                "one or two pressure", "estimated or known speed", "both pulse references",
                "paired noise estimates", "all four tabs", "changed embedded metadata")
    require(all(sum(test.startswith(prefix) for test in audit["tests"]) == 1 for prefix in required),
            "wrong browser checks")
    require({(row["viewport"], row["tab"]) for row in audit["layouts"]
             if row["painted"] and row["canvases"] > 0 and row["viewport"] == row["scrollWidth"]} ==
            {(w, p) for w in (340, 390, 900, 1440) for p in range(4)}, "layout coverage")
    require(set(audit["screenshots"]) == {name+".png" for name in (
        "propagation", "clock-flow", "models", "mobile", "identifiability", "validation")}, "screenshots")
    require(len(audit["downloads"]) == 14 and all(Path(k).name == k and k.endswith(".csv")
            for k in audit["downloads"]), "download scope")


def verify(web, raw, waves, clocks, origins, lab, independent, sensors):
    audit = read(web/"browser.json")
    check_browser(audit)
    require(audit["status"] == "PASS" and not audit["errors"] and not audit["external_requests"] and
            audit["page"] == digest(lab/"HealthHub-Pulse-Wave.html"), "wrong or failed browser run")
    for name, info in audit["downloads"].items():
        require(digest(web/name) == info["sha256"] and (web/name).stat().st_size == info["bytes"],
                "modified export")
    for name, fingerprint in audit["screenshots"].items():
        require(digest(web/name) == fingerprint, "modified evidence")
    results = {}
    for name, key, delay, count in (("high-sync", "lab-2", 0., 3), ("high-plus5", "lab-2", 5., 3),
                                    ("high-fractional", "lab-2", -9.95, 3), ("high-field", "lab-2", -9.95, 81),
                                    ("matched-sync", "lab-1", 0., 3), ("low-sync", "lab-0", 0., 3)):
        results[name] = pulse(web/(name+".csv"), raw, key, delay, count)
        require(results[name]["field_sha256"] == read(lab/"lab.json")["field_sha256"][int(key[-1])],
                "field checksum")
    frozen = [results[name]["physics_sha256"] for name in ("high-sync", "high-plus5", "high-fractional")]
    require(len(set(frozen)) == 1, "mutated physics")
    for name, case in (("matched-cycle", "C-match"), ("raw-cycle", "C-raw"), ("pressure-cycle", "C-pressure")):
        meta, header, rows = exported(web/(name+".csv"))
        original = np.loadtxt(waves/(case+".csv"), delimiter=",", skiprows=1)
        require(meta["case"] == case and np.array_equal(original, np.array(rows, float)) and
                header == (waves/(case+".csv")).read_text().splitlines()[0].split(","), "cycle export")
        results[name] = dict(rows=len(rows), exact=True)
    _, _, rows = exported(web/"benchmark.csv")
    nominal = np.loadtxt(waves/"B-vs-published.csv", delimiter=",", skiprows=1)
    extra = np.loadtxt(origins/"B-exploratory.csv", delimiter=",", skiprows=1)
    require(np.array_equal(np.column_stack((nominal, extra[:, 1:])), np.array(rows, float)), "benchmark export")
    results["benchmark"] = dict(rows=len(rows), exact=True)
    for name, key in (("single", "0D-240-0-5"), ("two", "1D-240-4-5")):
        _, _, rows = exported(web/(name+".csv"))
        check = read(clocks/"profiles.json")[key]
        for (delay, status, cost, forecast), expected in zip(rows, check, strict=True):
            require([float(delay), status, float(cost) if cost else None,
                     float(forecast) if forecast else None] == expected, "profile export")
        results[name] = dict(rows=len(rows), exact=True)
    meta, header, rows = exported(web/"design.csv")
    speed = independent/"speed.json"
    require(meta["design_sha256"] == digest(speed) and meta["source"] == "exploratory_spatial_ODE" and
            header == ["rate_Hz", "second_mmHg", "layout", "unknown_speed", "rank", "n",
                       "delay_sd_ms", "speed_sd_m_s"] and len(rows) == 36, "speed metadata")
    for row, ref in zip(rows, read(speed)["rows"], strict=True):
        freq, amp, loc, speed_flag, rank, count, lag, sigma = row
        require([int(freq), float(amp), loc, speed_flag, int(rank), int(count),
                 float(lag) if lag else None, float(sigma) if sigma else None] ==
                [ref["hz"], ref["second_mmHg"], ref["layout"], str(ref["unknown_speed"]).lower(),
                 ref["rank"], ref["n"], ref["delay_sd_ms"], ref["speed_sd_m_s"]], "speed design")
    results["design"] = dict(rows=len(rows), exact=True)
    meta, keys, rows = exported(web/"trials.csv")
    settings, ref = read(CFG.with_name("sensors.json")), sensors/"sensors.csv"
    require(meta["plan_sha256"] == digest(CFG.with_name("sensors.json")) and
            meta["table_sha256"] == digest(ref) and meta["source"] == "exploratory_paired_repeated_fits" and
            int(meta["seed"]) == settings["seed"] and int(meta["heldout_Hz"]) == read(CFG)["clock"]["holdout_Hz"]
            and len(rows) == 46, "clock skew export metadata")
    with ref.open(encoding="utf8", newline="") as stream:
        expected = csv.reader(stream)
        require(keys == next(expected), "paired trial header")
        for rendered, original in zip(rows, expected, strict=True):
            for key, item, value in zip(keys, rendered, original, strict=True):
                if key in {"key", "layout", "status"} or not value:
                    require(value == item, "sensor label or missing value")
                elif key in {"unknown_speed", "separate"}:
                    require(value.lower() == item, "wrong observation model")
                else:
                    require(float(item) == float(value) and np.isfinite(float(value)), "sensor trial value")
    results["trials"] = dict(rows=len(rows), exact=True)
    require({k+".csv" for k in results} == set(audit["downloads"]), "coverage mismatch")
    require(all(r["rows"] == audit["downloads"][k+".csv"]["rows"] for k, r in results.items()), "row count")
    return dict(status="PASS", html=audit["page"], rows=sum(r["rows"] for r in results.values()),
                unchanged=all(v == frozen[0] for v in frozen), checks=results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("web", "raw", "waves", "clocks", "origins", "lab", "independent", "sensors", "out"):
        parser.add_argument("--"+key, required=True, type=Path)
    args = vars(parser.parse_args())
    output = args.pop("out")
    result = verify(**args)
    with output.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False)
        stream.write("\n")
    print(result["status"], len(result["checks"]), "exports,", result["rows"], "rows")
