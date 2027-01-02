"""Common carotid artery and upper thoracic aorta of Boileau et al. 2015.

    python validation/boileau.py --source DIR   # rebuild data/boileau2015.json
    python validation/boileau.py --source DIR --corrections   # rebuild data/boileau2015_corrections.json
    python validation/boileau.py                # run both cases and print the errors

E. Boileau et al., A benchmark study of numerical schemes for one-dimensional
arterial blood flow modelling, Int. J. Numer. Meth. Biomed. Engng. 31(10), 2015,
doi:10.1002/cnm.2732. The authors' data supplement holds a three-dimensional
fluid-structure solution (Xiao, Alastruey, Figueroa 2014) and the results of six
one-dimensional codes. DIR is a folder with carotid/ and aorta/, each holding
3D.txt and one file per code; where the copy used here came from is written in
the JSON file. Needs NumPy.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from pathlib import Path

import numpy as np

from artery import ML, Artery, Terminal, balance, solve, steps_for

HERE = Path(__file__).resolve().parent
STORE = HERE / "data/boileau2015.json"                          # as imported, never edited
CORRECTIONS = HERE / "data/boileau2015_corrections.json"         # versioned changes applied by load()
CODES = ("DCG", "LCG", "FEM", "FVM", "McC", "STM")
QUANTITIES = ("p", "q", "dr", "dp")  # kPa, mL/s, mm, kPa: at mid-vessel; dp = inlet - outlet
METRICS = ("rms", "max", "sys", "dias")
ROW_LAG = {"DCG": 1}  # the DCG file starts one row later than the others (t = 0.001 s)


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def load(corrected: bool = True) -> dict:
    """The imported file, by default with the listed corrections. Both files stay as they are."""
    store = json.loads(STORE.read_text(encoding="utf-8"))
    if corrected:
        change = json.loads(CORRECTIONS.read_text(encoding="utf-8"))
        if digest(STORE) != change["applies_to_sha256"]:
            raise ValueError("the corrections belong to another version of boileau2015.json")
        for c in change["corrections"]:
            column = store["cases"][c["case"]]["published"][c["quantity"]][c["metric"]]
            i = CODES.index(c["code"])
            if column[i] != c["from"]:
                raise ValueError("the value to be corrected is not the one on record")
            column[i] = c["to"]
        for name, check in change["table_check"].items():
            store["cases"][name]["table_check"] = check
        store["version"] = change["version"]
    return store


def errors(own: dict, ref: dict) -> dict:
    """Percentages of the paper's equations (10)-(13).

    Pressure is divided by the reference at the same instant, the other
    quantities by the largest reference value of the cycle.
    """
    out = {}
    for name in QUANTITIES:
        a, b = np.asarray(own[name]), np.asarray(ref[name])
        rel = (a - b) / (b if name == "p" else b.max())
        out[name] = {
            "rms": 100 * math.sqrt(np.mean(rel ** 2)), "max": 100 * np.abs(rel).max(),
            "sys": 100 * (a.max() - b.max()) / b.max(),
            "dias": 100 * (a.min() - b.min()) / (b.min() if name == "p" else b.max()),
        }
    return out


def sample(time: np.ndarray, series: dict, case: dict, offset: float) -> dict:
    """One period at the instants of the 3D solution.

    The time of the 3D file starts `offset` after the start of the last cycle in
    the time of the inflow series. The latest complete period in `time` is used.
    """
    count, period = len(case["reference"]["p"]), case["period_s"]
    grid = case["last_cycle_s"] + offset + 0.001 * np.arange(count)
    grid += period * math.floor((time[-1] + 1e-9 - grid[-1]) / period)
    if grid[0] < time[0] - 1e-9:
        raise ValueError("the record is shorter than one period")
    return {name: np.interp(grid, time, series[name]) for name in QUANTITIES}


def inflow(case: dict, t: float) -> float:
    """m^3/s; mean + sum of a_k sin(2 pi k t/T + phi_k)."""
    f, w = case["inflow"], 2 * math.pi * t / case["period_s"]
    return ML * f["scale"] * (f["mean"] + sum(a * math.sin(k * w + b) for k, (a, b) in enumerate(zip(f["amplitude"], f["phase"]), 1)))


def root_mean_square(own: dict, ref: dict, scale: dict) -> dict:
    """Distance of two sets of curves in per cent of the largest value in scale."""
    return {q: 100 * math.sqrt(np.mean((np.asarray(own[q]) - np.asarray(ref[q])) ** 2)) / max(map(abs, scale[q])) for q in QUANTITIES}


def vessel(case: dict, alpha: float = 1.0) -> tuple[Artery, Terminal]:
    p = case["parameters"]
    v = Artery.from_wall(p["length_m"], math.sqrt(p["area_m2"] / math.pi), p["thickness_m"], p["modulus_pa"],
                         p_ref=p["pressure_pa"], rho=p["rho"], mu=p["mu"], zeta=p["zeta"], alpha=alpha)
    return v, Terminal(p["r1"], p["r2"], p["c"])


def cycles_needed(v: Artery, bed: Terminal, period: float) -> int:
    """Periods until the start-up transient has shrunk by exp(-12), plus the recorded one.

    The slowest mode empties the bed and the vessel together through R2.
    """
    return 1 + math.ceil(12 * bed.r2 * (bed.c + 2 * v.area * v.length / v.beta) / period)


def run(case: dict, cells: int = 64, alpha: float = 1.0) -> dict:
    """The last cycle in the paper's units plus diagnostics."""
    v, bed = vessel(case, alpha)
    period = case["period_s"]
    count, cycles = steps_for(v, cells, period, courant=0.7, margin=1.6), cycles_needed(v, bed, case["period_s"])
    mean = ML * case["inflow"]["scale"] * case["inflow"]["mean"]
    start = v.area_at(mean * (bed.r1 + bed.r2)), mean, mean * bed.r2
    r = solve(v, bed, cells=cells, dt=period / count, steps=cycles * count, flow=lambda t: inflow(case, t), start=start)
    series = {
        "p": r.p_mid / 1e3, "q": r.q_mid / ML, "dp": (r.p_in - r.p_out) / 1e3,
        "dr": 1e3 * (np.sqrt(r.a_mid / math.pi) - math.sqrt(v.area / math.pi)),
    }
    own = sample(r.time, series, case, case["offset_s"])
    before = sample(r.time[:-count], {k: s[:-count] for k, s in series.items()}, case, case["offset_s"])
    return {"curves": own, "cells": cells, "steps_per_cycle": count, "cycles": cycles, "largest_courant": float(r.largest_courant),
            "cycle_to_cycle": float(max(np.abs(own[k] - before[k]).max() / np.ptp(own[k]) for k in QUANTITIES)),
            "volume_error": float(np.abs(balance(r)).max() / np.abs(r.dt * r.q_in).max())}


def compare(name: str, cells: int = 64, alpha: float = 1.0) -> dict:
    """Errors against the 3D solution, next to those of the six codes.

    The distance from the median of the codes is given twice: with the inflow
    as printed, and with its mean replaced by the mean flow the codes really
    carry (five of them carry 0.25 % less than printed in the aorta).
    """
    case = load()["cases"][name]
    done = run(case, cells, alpha)
    own, ref, middle = done.pop("curves"), case["reference"], case["median_of_codes"]
    flow = float(np.median([c["mean_flow"] for c in case["codes"].values()]))
    printed = case["inflow"]["scale"] * case["inflow"]["mean"]
    equal = own if abs(flow / printed - 1) < 1e-4 else run({**case, "inflow": {**case["inflow"], "mean": flow / case["inflow"]["scale"]}}, cells, alpha)["curves"]
    codes = case["codes"].values()
    return {
        "case": name, "alpha": alpha, **done, "errors": errors(own, ref),
        "range_of_codes": {q: {m: [f(c["errors"][q][m] for c in codes) for f in (min, max)] for m in METRICS} for q in QUANTITIES},
        "from_median": root_mean_square(own, middle, ref),
        "farthest_code": {q: max(c["from_median"][q] for c in codes) for q in QUANTITIES},
        "mean_flow_printed": printed, "mean_flow_of_codes": flow,
        "equal_mean_flow": {"errors": errors(equal, ref), "from_median": root_mean_square(equal, middle, ref)},
        "curves": {k: [round(float(x), 5) for x in s] for k, s in own.items()},
    }


# --------------------------------------------------------------------------
# Import and check of the published data
# --------------------------------------------------------------------------

def table_gaps(source: Path, name: str, case: dict, offset: float, lag: dict) -> np.ndarray:
    """Recomputed minus printed errors, by code, quantity and measure."""
    made = []
    for code in CODES:
        d = np.loadtxt(source / name / f"{code}.txt")
        made.append(errors(sample(d[:, 0], dict(zip(QUANTITIES, d[:, 1:].T)), case, offset + 0.001 * lag.get(code, 0)), case["reference"]))
    return np.array([[[made[i][q][m] - case["published"][q][m][i] for m in METRICS] for q in QUANTITIES] for i in range(len(CODES))])


def alignments(source: Path, name: str, case: dict) -> dict:
    """Three different claims about time, kept apart.

    timestamp: equal times in all files, at an origin chosen without the table (0 and 55 ms).
    row: equal row numbers, which shifts DCG by 1 ms because its file starts one row later.
    search: the origin in 50 to 63 ms that fits the printed table best. This uses the table, so
    agreement after the search is no independent confirmation of the origin.
    """
    def count(ms: int, lag: dict) -> dict:
        try:
            gap = np.abs(table_gaps(source, name, case, 0.001 * ms, lag))
        except ValueError:
            return {"offset_ms": ms, "numbers_compared": None, "reason": "at least one file of this copy holds no complete period from this origin"}
        return {"offset_ms": ms, "numbers_compared": int(gap.size), "within_rounding": int((gap <= 0.0051).sum()), "within_0.012": int((gap <= 0.012).sum()), "mean_difference": round(float(gap.mean()), 4), "largest_difference": float(gap.max())}
    searched = {kind: min((count(ms, lag) for ms in range(50, 64)), key=lambda r: r["mean_difference"]) for kind, lag in (("equal times", {}), ("equal rows", ROW_LAG))}
    return {"timestamp": [count(ms, {}) for ms in (0, 55)], "row": [count(ms, ROW_LAG) for ms in (0, 55)], "search": searched}


def correct(source: Path) -> dict:
    """Recompute everything that the corrected number enters."""
    change = json.loads(CORRECTIONS.read_text(encoding="utf-8"))
    store = json.loads(STORE.read_text(encoding="utf-8"))
    change["applies_to_sha256"] = digest(STORE)
    for c in change["corrections"]:
        case = store["cases"][c["case"]]
        case["published"][c["quantity"]][c["metric"]][CODES.index(c["code"])] = c["to"]
        c["recomputed"] = case["codes"][c["code"]]["errors"][c["quantity"]][c["metric"]]
    change["table_check"], change["alignments"] = {}, {}
    for name, case in store["cases"].items():
        scan = {k: float(np.abs(table_gaps(source, name, case, 0.001 * k, ROW_LAG)).mean()) for k in range(50, 64)}
        best = min(scan, key=scan.get)
        if 0.001 * best != case["offset_s"]:
            raise ValueError("the correction changes the chosen offset")
        gap = np.abs(table_gaps(source, name, case, 0.001 * best, ROW_LAG))
        change["table_check"][name] = {"numbers_compared": int(gap.size), "within_rounding": int((gap <= 0.0051).sum()), "largest_difference": float(gap.max()), "mean_difference_by_offset_ms": {str(k): round(x, 4) for k, x in scan.items()}}
        change["alignments"][name] = alignments(source, name, case)
    return change


def rebuild(source: Path) -> dict:
    """Read the supplement, check it against the printed tables, keep what is needed."""
    store = json.loads(STORE.read_text(encoding="utf-8"))
    for name, case in store["cases"].items():
        table = np.loadtxt(source / name / "3D.txt")
        if not np.allclose(table[:, 0], 0.001 * np.arange(len(table)), atol=1e-9):
            raise ValueError("unexpected sampling of the 3D solution")
        case["reference"] = {q: table[:, i].tolist() for i, q in enumerate(QUANTITIES, 1)}
        files = {code: np.loadtxt(source / name / f"{code}.txt") for code in CODES}

        def curves(offset: float, lag: bool) -> dict:
            return {code: sample(d[:, 0], dict(zip(QUANTITIES, d[:, 1:].T)), case, offset + 0.001 * (lag and ROW_LAG.get(code, 0)))
                    for code, d in files.items()}

        def gaps(offset: float) -> np.ndarray:
            made = {code: errors(c, case["reference"]) for code, c in curves(offset, True).items()}
            return np.array([[[made[code][q][m] - case["published"][q][m][i] for m in METRICS] for q in QUANTITIES] for i, code in enumerate(CODES)])

        # The start of the 3D cycle is not stated to the millisecond: find the one that returns the printed tables.
        scan = {k: float(np.abs(gaps(0.001 * k)).mean()) for k in range(50, 64)}
        best = min(scan, key=scan.get)
        gap = np.abs(gaps(0.001 * best))
        case["offset_s"] = 0.001 * best
        case["table_check"] = {
            "numbers_compared": int(gap.size), "within_rounding": int((gap <= 0.0051).sum()), "largest_difference": float(gap.max()),
            "mean_difference_by_offset_ms": {str(k): round(x, 4) for k, x in scan.items()},
        }
        codes = curves(case["offset_s"], False)
        stack = {q: np.array([codes[code][q] for code in CODES]) for q in QUANTITIES}
        middle = {q: np.median(s, axis=0) for q, s in stack.items()}
        case["median_of_codes"] = {q: [float(f"{x:.7g}") for x in s] for q, s in middle.items()}
        case["codes"] = {
            code: {"mean_flow": float(codes[code]["q"].mean()), "mean_pressure": float(codes[code]["p"].mean()),
                   "errors": errors(codes[code], case["reference"]), "from_median": root_mean_square(codes[code], middle, case["reference"])}
            for code in CODES}
    return store


def write(store: dict) -> None:
    """One line per list so that the file stays readable."""
    def text(x: object, pad: str) -> str:
        if isinstance(x, dict) and any(isinstance(y, (dict, list)) for y in x.values()):
            return "{\n" + ",\n".join(f"{pad} {json.dumps(k)}: {text(y, pad + ' ')}" for k, y in x.items()) + f"\n{pad}}}"
        return json.dumps(x, ensure_ascii=False)
    STORE.write_text(text(store, "") + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--source", type=Path, help="folder with the supplement; rebuilds the stored file")
    parser.add_argument("--corrections", action="store_true", help="with --source: only recompute the correction file")
    args = parser.parse_args(argv)
    if args.source and args.corrections:
        CORRECTIONS.write_text(json.dumps(correct(args.source), indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        return 0
    if args.source:
        store = rebuild(args.source)
        write(store)
        for name, case in store["cases"].items():
            c = case["table_check"]
            print(f"{name}: offset {1000 * case['offset_s']:.0f} ms, {c['within_rounding']} of {c['numbers_compared']} printed numbers returned, largest difference {c['largest_difference']:.3f}")
        return 0
    for name in ("carotid", "aorta"):
        done = compare(name)
        print(name, f"{done['cycles']} cycles of {done['steps_per_cycle']} steps, cycle to cycle {done['cycle_to_cycle']:.1e}")
        for q in QUANTITIES:
            low, high = done["range_of_codes"][q]["rms"]
            print(f"  {q:3} rms {done['errors'][q]['rms']:.2f} % (codes {low:.2f} to {high:.2f}), from the median of the codes {done['from_median'][q]:.3f} %, "
                  f"at equal mean flow {done['equal_mean_flow']['from_median'][q]:.3f} % (farthest code {done['farthest_code'][q]:.3f})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
