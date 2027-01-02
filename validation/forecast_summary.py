"""Compact record of a full R5B run for the repository.

    python validation/forecast_summary.py RUN_FOLDER [--manifest FILE]
    python validation/forecast_summary.py RUN_FOLDER --check      # compare a new run with the stored record

Reads r5b.json of forecast_study.py, keeps every decision and every unit's skills, and writes
reports/claude/results/r5b.json. --manifest also releases the withheld seeds, after checking
them against the digest in the freeze.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
RESULTS = HERE.parent / "reports/claude/results"
SKILLS = ("predictive_gain", "state_vs_reset", "state_vs_memoryless")


def short(x: object) -> object:
    if isinstance(x, float):
        return float(f"{x:.6g}")
    if isinstance(x, dict):
        return {k: short(v) for k, v in x.items()}
    return [short(v) for v in x] if isinstance(x, list) else x


def highest_rate(count: int, studies: int, level: float = 0.95) -> float:
    """Exact one-sided upper limit (Clopper-Pearson) for count wrong decisions in a number of studies."""
    from math import comb
    low, high = count / studies, 1.0
    for _ in range(60):
        p = (low + high) / 2
        if sum(comb(studies, k) * p ** k * (1 - p) ** (studies - k) for k in range(count + 1)) > 1 - level:
            low = p
        else:
            high = p
    return high if count < studies else 1.0


def compact(raw: bytes) -> dict:
    run = json.loads(raw)
    if any(e["id"] == "F5b" and e["status"] != "PENDING" for e in run["experiments"]):
        raise SystemExit("F5b of forecast_study.py is superseded and its result is not accepted; use candidate_rounds.py (reports/claude/R5B_AMENDMENT_1.md)")
    out = {**{k: v for k, v in run.items() if k != "experiments"}, "full_output_sha256": hashlib.sha256(raw).hexdigest(), "experiments": []}
    for e in run["experiments"]:
        if e["id"] == "F4":
            units = e.pop("units")
            e["unit_columns"] = ["unit", *(f"next_event {s}" for s in SKILLS), *(f"fixed_300 {s}" for s in SKILLS), "coverage", "eligible", "missed", "false", "late", "abstained", "faults", "strong a", "strong b"]
            e["units"] = [[u["unit"], *(u["horizons"][h]["skills"][s] for h in ("next_event", "fixed_300") for s in SKILLS), u["horizons"]["next_event"]["coverage"], u["eligible"], u["missed"], u["false"], u["late"], u["abstained"], len(u["faults"]), u["chosen"]["a"]["strong"], u["chosen"]["b"]["strong"]] for u in units]
            for row in e["rows"]:
                mine = [u for u in units if u["mechanism"] == row["mechanism"]]
                row["fixed_300_mean_skill"] = {s: sum(u["horizons"]["fixed_300"]["skills"][s] for u in mine) / len(mine) for s in SKILLS}
                row["mean_errors_ml_s"] = {h: {c: {m: {k: sum(u["horizons"][h]["channels"][c]["models"][m][k] for u in mine) / len(mine) for k in ("mae", "rmse", "bias")} for m in mine[0]["horizons"][h]["channels"][c]["models"]} for c in ("a", "b")} for h in ("next_event", "fixed_300")}
                row["upper_limit_of_rate"] = {s: highest_rate(row[s], row["studies"]) for s in ("predictive_gain", "state_attribution")}
        out["experiments"].append(short(e))
    return out


def differences(new: dict, old: dict) -> list[str]:
    """Statuses, decisions and counts must be equal, skills equal within 1e-5 on any platform."""
    found = [f"{a['id']}: {a['status']} instead of {b['status']}" for a, b in zip(new["experiments"], old["experiments"]) if (a["id"], a["status"]) != (b["id"], b["status"])]
    a, b = ({e["id"]: e for e in x["experiments"]}["F4"] for x in (new, old))
    for r, s in zip(a["rows"], b["rows"]):
        keys = ("mechanism", "studies", "invalid", "predictive_gain", "state_attribution", "checks")
        if [r[k] for k in keys] != [s[k] for k in keys]:
            found.append(f"{r['mechanism']}: other decisions")
    if len(a["units"]) != len(b["units"]):
        return found + ["other number of units"]
    for u, v in zip(a["units"], b["units"]):
        if u[0] != v[0] or u[8:] != v[8:] or max(abs(x - y) for x, y in zip(u[1:8], v[1:8])) > 1e-5:
            found.append(f"unit {u[0]}")
    return found


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("run", type=Path)
    parser.add_argument("--manifest", type=Path)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--out", type=Path, default=RESULTS)
    args = parser.parse_args(argv)
    if args.manifest:
        raw = args.manifest.read_bytes()
        if hashlib.sha256(raw).hexdigest() != json.loads((HERE / "data/r5b_freeze.json").read_text(encoding="utf-8"))["withheld"]["sha256"]:
            raise SystemExit("the manifest is not the one that was frozen")
        (args.out / "r5b_withheld.json").write_bytes(raw)
    made = compact((args.run / "r5b.json").read_bytes())
    if args.check:
        found = differences(made, json.loads((RESULTS / "r5b.json").read_text(encoding="utf-8")))
        print("\n".join(found) if found else "the run agrees with the stored record")
        return int(bool(found))
    lines = json.dumps(made, allow_nan=False).replace('{"id"', '\n{"id"').replace('["withheld-', '\n["withheld-')
    (args.out / "r5b.json").write_text(lines + "\n", encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
