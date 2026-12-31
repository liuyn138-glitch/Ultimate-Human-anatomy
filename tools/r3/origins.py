"""Secondary time-origin experiments. No fitting, no changes to the registered drive."""
import argparse
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import zipfile

import numpy as np

from hh.pulse.boileau import SCHEMES, checked, sources
from hh.pulse.cases import load_window, read, scenario, write
from hh.pulse.physics import ROOT, protocol, require
from .metrics import carotid_columns, csv_table, digest, published_errors

SPEC = ROOT/"examples/r3/origins.json"


def archive(data, item, n):
    tables = {}
    with zipfile.ZipFile(BytesIO(checked(data, item))) as z:
        for name in z.namelist():
            if "/NumData/" not in name or not name.endswith(".txt"):
                continue
            b = z.read(name)
            require(sha256(b).hexdigest() == item["members"][name], "unexpected member")
            a = np.loadtxt(BytesIO(b))
            code = Path(name).stem
            require(a.ndim == 2 and a.shape[1] == 5 and a.shape[0] >= n and np.isfinite(a).all(),
                    "invalid external table")
            start = int(code == "DCG")
            require(abs(a[:, 0]*1000-np.arange(start, start+len(a))).max() < 1e-6,
                    "archive has missing or out-of-order observations")
            tables[code] = a
    require(set(tables) == set(SCHEMES) | {"3D"} and len(tables["3D"]) == n, "incomplete archive")
    return tables


def select(a, n, base_ms, offset_ms, by_row):
    """Exact rows only. Return both limits including last observation."""
    start = int(round(a[0, 0]*1000))
    i = base_ms+offset_ms-(0 if by_row else start)
    while i+n > len(a):
        i -= n
    require(i >= 0, "no complete period")
    return a[i:i+n, 1:], i+start, i+start+n-1


def compare_table(name, info, printed, tables):
    results, gaps = [], []
    n = info["n"]
    ref = tables["3D"][:, 1:]
    for offset in info["origins_ms"]:
        for method in ("timestamp", "row"):
            errors = []
            for code in SCHEMES:
                a, t1, t2 = select(tables[code], n, info["base_ms"], offset, method == "row")
                values = published_errors(a, ref, count=n)
                for field, measures in values.items():
                    for measure, value in measures.items():
                        printed_value = printed[code][field][measure]
                        delta = value-printed_value
                        errors.append(abs(delta))
                        gaps.append(dict(benchmark=name, method=method, offset_ms=offset, scheme=code,
                                         first_ms=t1, last_ms=t2, quantity=field, metric=measure,
                                         mean_flow_ml_s=float(a[:, 1].mean()), printed_pct=printed_value,
                                         computed_pct=value, delta_pp=delta))
            results.append(dict(benchmark=name, method=method, offset_ms=offset,
                                compared=len(errors), mean_abs_pp=float(np.mean(errors)), max_abs_pp=max(errors),
                                within_half_digit=sum(e <= .005 for e in errors),
                                within_pr20_range=sum(e <= .012 for e in errors)))
    return results, gaps


def primary_table(data):
    spec = read(SPEC)
    item, = [r for r in sources() if r["name"].startswith("Benchmark2")]
    info = spec["carotid"]
    return compare_table("carotid", info, spec["paper"]["carotid"]["values_pct"],
                         archive(data, item, info["n"]))


def alternate_drive(data, raw, out, extra):
    cfg = protocol()
    n = cfg["solver"]["cells"][-1]
    case = cfg["carotid"]
    cycle = case["reported_cycle"]
    nominal, negative = case["add_s"], case["negative_control_s"]
    require(nominal != extra and extra != negative, "duplicate origin")
    case["add_s"] = extra
    try:
        terminal, history, retained = scenario("B", n, 1, data, cfg)
    except Exception as exc:
        write(out/"failure.json", dict(add_s=extra, error=str(exc), details=getattr(exc, "detail", {})))
        raise
    w = retained[cycle]
    inputs = [("control", negative, load_window(raw, "B-no-origin", n, cycle=cycle)),
              ("registered", nominal, load_window(raw, "B", n, cycle=cycle)),
              ("exploratory", extra, w)]
    write(out/"exploratory_ledger.json", dict(steps=sum(row["steps"] for row in history), history=history,
                                              cycle=cycle, cells=n, final_cycle=terminal.diagnostics["cycle"],
                                              fields_sha256=digest(w.trace), receipts_sha256=digest(w.receipts)))
    item, = [r for r in sources() if r["name"].startswith("Benchmark2")]
    table = archive(data, item, case["n_samples"])["3D"]
    t, ref = table[:, 0], table[:, 1:]
    comparisons, result = [], {}
    for status, seconds, window in inputs:
        measured = carotid_columns(window.stations(t), window.tube)
        result[status] = dict(add_s=seconds, digest=digest(window.trace), cycle=window.diagnostics["cycle"],
                              errors_pct=published_errors(measured, ref))
        if status == "exploratory":
            for time, (p, q, dr, dp) in zip(t, measured, strict=True):
                comparisons.append(dict(t_s=time, p_kPa=p, q_ml_s=q, dr_mm=dr, dp_kPa=dp))
    csv_table(out/"B-exploratory.csv", comparisons)
    return result


def audit(data, raw, out):
    out.mkdir(parents=True)
    spec = read(SPEC)
    rows, gaps = primary_table(data)
    info = spec["aorta"]
    more, details = compare_table("aorta", info, spec["paper"]["aorta"]["values_pct"],
                                  archive(data, spec["secondary_input"], info["n"]))
    csv_table(out/"printed.csv", gaps+details)
    csv_table(out/"agreement.csv", rows+more)
    result = alternate_drive(data, raw, out, spec["carotid"]["candidate_ms"]/1000)
    write(out/"origins.json", result)
    for key, row in result.items():
        print(key, row["add_s"], [v["RMS"] for v in row["errors_pct"].values()])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("data", "raw", "out"):
        parser.add_argument("--"+key, required=True, type=Path)
    args = parser.parse_args()
    audit(**vars(args))
