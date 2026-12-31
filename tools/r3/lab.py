"""Build an offline Chinese single-file laboratory from native FV runs and reviewed results."""
import argparse
from base64 import b64encode
import csv
import hashlib
from html.parser import HTMLParser
from itertools import product
import json
import math
from pathlib import Path

import numpy as np
from scipy.special import erf

from hh.pulse.cases import case_key, load_window, read, write
from hh.pulse.physics import CONFIG, ML, protocol, require
from hh.pulse.solver import pressure
from .metrics import digest
from .sensor_trials import checked_results

HERE = Path(__file__).resolve().parent
PAGE = "HealthHub-Pulse-Wave.html"


def pack(a):
    data = np.ascontiguousarray(a, dtype="<f8")
    require(np.isfinite(data).all() and data.size > 0, "invalid lab signal")
    return dict(shape=list(data.shape), sha256=digest(data), data=b64encode(data.tobytes()).decode("ascii"))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def lumped(t, load, cfg):
    """Closed-form Gaussian convolution. p_c(0)=p_v. Same *prescribed* Q as in the pipe."""
    amp, center, width = cfg["gaussian_peak_ml_s"]*ML, cfg["gaussian_peak_s"], cfg["gaussian_width_s"]
    tau = load.cap*load.rd
    s = width/(2*tau)
    qin = amp*np.exp(-((t-center)/width)**2)
    pc = load.pv+(math.sqrt(math.pi)*amp*width/(2*load.cap) * np.exp(-(t-center)/tau+s*s)
                  * (erf((t-center)/width-s)-erf(-center/width-s)))
    return pc+load.rp*qin, qin, pc


def pulse_set(raw, case, cfg, entry):
    lab = cfg["lab"]
    w = load_window(raw, case, lab["spatial_cells"])
    require(digest(w.trace) == entry["fields_sha256"] and digest(w.frames) == entry["frames_sha256"] and
            digest(w.receipts) == entry["receipts_sha256"] and w.load.kind == "rcr", "unverified signals")
    t = np.linspace(0., lab["pulse_separation_ms"]*.001, lab["samples"])
    x = np.linspace(0., w.tube.length, lab["locations"])
    profiles = w.profiles(t, x)
    a, q = profiles[:, :, 0], profiles[:, :, 1]
    array = np.stack((pressure(w.tube, a), q, a), axis=-1)
    require(len(x) % 2 == 1 and abs(w.time[-1]-t[-1]) < 1e-14, "sampling domain")
    # Use high-order native mid-face reconstruction, same series as for verification.
    array[:, [0, len(x)//2, len(x)-1], :] = w.stations(t)
    pc, qd = (np.interp(t, w.time, w.trace[:, i]) for i in (6, 8))
    terminal = np.column_stack((*lumped(t, w.load, lab), pc, qd))
    return dict(label=case, native_sha256=entry["fields_sha256"], native_steps=len(w.trace)-1,
                dt_s=w.dt, load=entry["load"], tube=entry["tube"], Ad=w.tube.ad, p0=w.tube.pref,
                Zc=w.tube.zc, cd=w.tube.cd, field=pack(array), aux=pack(terminal))


def numeric(path):
    values = np.loadtxt(path, delimiter=",", skiprows=1)
    return pack(values)


def rows(path):
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def check_design(speed, cfg):
    """Do not accept a complete-looking table with a missing experimental factor."""
    clock = cfg["clock"]
    expected = set(product(clock["rates_Hz"], clock["second_mmHg"],
                           ["inlet", "duplicate_inlet", "inlet_terminal"], [False, True]))
    items = speed["rows"]
    require(len(items) == len(expected) and speed["delay_ms"] == 5. and
            {(r["hz"], r["second_mmHg"], r["layout"], r["unknown_speed"])
             for r in items} == expected, "incomplete design")
    for row in items:
        n = row["n"]
        sd, c_sd = row["delay_sd_ms"], row["speed_sd_m_s"]
        require(n == (5 if row["unknown_speed"] else 4) and 0 < row["rank"] <= n and
                (sd is None) == (row["rank"] < n) and
                (c_sd is not None) == (row["unknown_speed"] and row["rank"] == n) and
                all(v is None or 0 < v < math.inf for v in (sd, c_sd)) and
                row["precision"] == (sd is not None and sd <= clock["max_sd_ms"]), "inconsistent design")


def payload(raw, waves, clocks, origins, independent, sensors):
    cfg = protocol()
    manifest = read(waves/"manifest.json")
    speed = read(independent/"speed.json")
    check_design(speed, cfg)
    sensor_results = checked_results(sensors, independent)
    cross = read(independent/"independent.json")
    require(cross["inputs_sha256"] == sha(CONFIG) and len(speed["rows"]) == 36 and
            cross["decisions"]["consistent"] == len(rows(waves/"decision.csv")), "supplementary design")
    registered = manifest["run_inputs"]
    require(registered["configuration"] == sha(CONFIG) and registered == read(raw/"inputs.json"),
            "different study")
    for file, h in registered["modules"].items():
        require(sha(CONFIG.parents[2]/"hh/pulse"/file) == h, "different engine")
    jobs = {j["name"]: j for j in manifest["jobs"]}
    pulses = []
    for i, factor in enumerate(cfg["lab"]["reflected_Rp_factors"]):
        key = "lab-"+str(i)
        label = case_key(key, cfg["lab"]["spatial_cells"], 1)
        item = pulse_set(raw, key, cfg, jobs[label])
        require(abs(item["load"]["rp"]/item["Zc"]-factor) < 1e-12, "wrong load")
        pulses.append(item)
    branch = read(waves/"C.json")
    database = ["C-match", "C-raw", "C-pressure"]
    cycle = [numeric(waves/(name+".csv")) for name in database]
    require(all(arr["shape"] == [cfg["renal"]["samples"], 12] for arr in cycle), "cycle fields")
    decisions = rows(waves/"decision.csv")
    timings = read(clocks/"timing.json")
    require(timings["all_time_offsets_isolated"], "clock contamination")
    profiles = read(clocks/"profiles.json")
    fit = []
    for row in timings["series"]:
        fixed, free = row["assumed_sync"], row["estimate_lag"]
        fit.append(dict(model=row["model"], rate=row["rate_Hz"], lag=row["delay_ms"], amp=row["second_mmHg"],
                        name=row["key"], rank=row["information"]["rank"],
                        bound=row["information"]["delay_sd_ms"], spectrum=row["information"]["singular_values"],
                        fixed=fixed["noise_free"], truth=row["truth"],
                        free=None if free is None else dict(sd=free["sd"][3],
                            interval=[v[3] for v in free["interval95"]], median=free["median"][3],
                            edge=len(free["boundary_trials"]), failed=len(free["failed"])),
                        profile=profiles[row["key"]]))
    b = read(waves/"B.json")
    study = read(waves/"A.json")
    phase = read(waves/"phase.json")
    aggregate = read(waves/"checks.json")
    require(len(decisions) > 0 and all(v is True for v in aggregate["local"].values()) and
            not aggregate["clinical_validation"], "incomplete analysis")
    origin = read(origins/"origins.json")
    require(origin["registered"]["errors_pct"] == b["primary"] and
            origin["control"]["errors_pct"] == b["wrong_origin"], "inconsistent origin controls")
    trace = np.loadtxt(waves/"B-vs-published.csv", delimiter=",", skiprows=1)
    alt = np.loadtxt(origins/"B-exploratory.csv", delimiter=",", skiprows=1)
    require(np.array_equal(trace[:, 0], alt[:, 0]), "archive grids differ")
    snapshots = {name: [dict(n=r["cells"], div=r["divisor"], loss=r["signed_loss"],
                             time=r["travel_s"], err=r["travel_error_relative"],
                             reflect=r["ratio_backward_forward"], p=r["signals"]["out_p"]["rms_ac_relative"],
                             p_exact=r.get("nonlinear_outlet", {}).get("p", {}).get("rms_ac_relative"),
                             steps=r["steps"]) for r in item["matrix"]] for name, item in study.items()}
    return dict(schema="HealthHub.pulse.lab.v1", config=cfg, config_sha256=sha(CONFIG),
                solver_sha256=hashlib.sha256(json.dumps(registered["modules"], sort_keys=True).encode()).hexdigest(),
                arrays=dict(field=["p_Pa", "Q_m3_s", "A_m2"],
                            aux=["p0D_Pa", "Q0D_m3_s", "Pc0D_Pa", "Pc_Pa", "Qd_m3_s"]),
                pulses=pulses, cycle=cycle, models=[branch["nonlinear"][s] for s in database],
                decision=decisions, properties=branch["units"], echoes=branch["echoes"],
                design=speed, design_sha256=sha(independent/"speed.json"), fit=fit, sensors=sensor_results,
                common=read(waves/"common.json"), samples=timings["n_datasets"],
                phase=phase, budget=rows(waves/"phase-budget.csv"),
                a=snapshots, b=pack(np.column_stack((trace, alt[:, 1:]))), origin=origin,
                summary=dict(jobs=len(jobs), windows=manifest["windows"], steps=manifest["total_steps"],
                             maxima=manifest["max_abs"], checks=aggregate))


class FileOnly(HTMLParser):
    """Check actual HTML attributes, independent of identifiers in inline scripts."""
    def handle_starttag(self, tag, attrs):
        for key, value in attrs:
            if key in ("src", "href", "srcset", "data", "xlink:href", "poster", "action"):
                require(key in ("href", "xlink:href") and value and value.startswith("#"),
                        "external resource "+tag+" "+key)


def build(raw, waves, clocks, origins, independent, sensors, out):
    data = payload(raw, waves, clocks, origins, independent, sensors)
    text = json.dumps(data, separators=(",", ":"), ensure_ascii=False, allow_nan=False).replace("<", r"\u003c")
    page = (HERE/"lab.html").read_text("utf-8")
    for key, name in (("STYLE", "lab.css"), ("SCRIPT", "lab.js")):
        page = page.replace("@@"+key+"@@", (HERE/name).read_text("utf-8"))
    require(page.count("@@DATA@@") == 1 and page.count("@@HASH@@") == 1, "inline template incomplete")
    page = page.replace("@@HASH@@", hashlib.sha256(text.encode()).hexdigest())
    check = FileOnly()
    check.feed(page)
    check.close()
    out.mkdir(parents=True)
    with (out/PAGE).open("x", encoding="utf-8", newline="\n") as f:
        f.write(page.replace("@@DATA@@", text))
    write(out/"lab.json", dict(html_sha256=sha(out/PAGE), bytes=(out/PAGE).stat().st_size,
                              field_sha256=[r["field"]["sha256"] for r in data["pulses"]],
                              solver_sha256=data["solver_sha256"], configuration=data["config_sha256"],
                              embedded_data_sha256=hashlib.sha256(text.encode()).hexdigest(),
                              generator={name: sha(HERE/name) for name in ("lab.py", "lab.html", "lab.css", "lab.js")}))
    print(out/PAGE, (out/PAGE).stat().st_size)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("raw", "waves", "clocks", "origins", "independent", "sensors", "out"):
        parser.add_argument("--"+key, required=True, type=Path)
    build(**vars(parser.parse_args()))
