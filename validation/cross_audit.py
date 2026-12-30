"""Compare numbers published in examples/experiments.json with our references.

    python validation/cross_audit.py --experiments FILE --out build/claude/cross-01

The file is written by the primary implementation. Every comparable statistic is
recomputed here from the parameters stated next to it; round-off statistics are
only checked against the 1e-9 limit.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

from analytical_reference import periodic_state, steady_fixed_pressure, steady_fixed_total_flow, steady_flow
from check import FAIL, PASS, prepare_output, write_json
from conservation import mean
from convergence import observed_order
from dataset import InputError, sha256
from discrete_reference import continuous_samples, transfer_solution
from spec import CASES, Bed, Drive

ROUND_OFF = ("cyclic_balance_ml_s", "max_abs_balance_ml_s", "periodic_error_mmHg", "net_volume_ml", "max_invariance_error_ml_s")
TOLERANCE = 1e-9


def expected(entry: dict) -> dict[str, float | list[float]]:
    bed = Bed(entry["bed"]["rp"], entry["bed"]["rd"], entry["bed"]["c"])
    drive = Drive(amplitude=entry["amplitude_mmHg"], pv=entry["pv_mmHg"])
    n = entry["steps"]
    states, exact = transfer_solution(bed, drive, n), continuous_samples(bed, drive, n)
    errors = [abs(a.pc - b.pc) for a, b in zip(states, exact)]
    qin, qout = [s.qin for s in states], [s.qout for s in states]
    return {
        "analytical_mean": steady_flow(bed, drive.mean), "mean_in": mean(qin), "mean_out": mean(qout),
        "max_pressure_error_mmHg": max(errors), "rms_pressure_error_mmHg": math.sqrt(math.fsum(e * e for e in errors) / n),
        "max_qin_error_ml_s": max(errors) / bed.rp, "max_qout_error_ml_s": max(errors) / bed.rd,
        "inlet_range_ml_s": [min(qin), max(qin)], "outlet_range_ml_s": [min(qout), max(qout)],
        "t0_pc_mmHg": states[-1].pc, "t0_exact_mmHg": periodic_state(bed, drive, 0.0).pc,
    }


def compare(path: str, got: object, want: object, rows: list[dict]) -> None:
    pairs = zip(got, want) if isinstance(want, (list, tuple)) else [(got, want)]
    gap = max(abs(a - b) for a, b in pairs)
    rows.append({"value": path, "difference": gap, "status": PASS if gap <= TOLERANCE else FAIL})


def run(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    rows: list[dict] = []
    entries = [(f"cases/{c}/{s}", e) for c, sides in data["cases"].items() for s, e in sides.items()]
    for side, series in data["refinements"].items():
        entries += [(f"refinements/{side}/{e['steps']}", e) for e in series]
        for coarse, fine in zip(series, series[1:]):
            want = observed_order(expected(coarse)["max_pressure_error_mmHg"], expected(fine)["max_pressure_error_mmHg"])
            compare(f"refinements/{side}/{fine['steps']}/observed_order", fine["observed_order"], want, rows)
    unknown = set()
    for name, entry in entries:
        want = expected(entry)
        for key, value in entry.items():
            if key in want:
                compare(f"{name}/{key}", value, want[key], rows)
            elif key in ROUND_OFF:
                rows.append({"value": f"{name}/{key}", "difference": abs(value), "status": PASS if abs(value) <= TOLERANCE else FAIL})
            elif key not in ("bed", "steps", "amplitude_mmHg", "pv_mmHg", "error_ratio", "observed_order"):
                unknown.add(key)
    for case, conditions in data["steady_LR_ml_s"].items():
        pressure = steady_fixed_pressure(CASES[case], 90.0)
        _, total = steady_fixed_total_flow(CASES[case], 18.0)
        compare(f"steady/{case}/dp_90", conditions["dp_90"], [pressure["L"], pressure["R"]], rows)
        compare(f"steady/{case}/total_18", conditions["total_18"], [total["L"], total["R"]], rows)
    failed = [r for r in rows if r["status"] == FAIL]
    return {"schema": "healthhub.claude.cross-audit.v1", "verdict": FAIL if failed or unknown else PASS, "sha256": sha256(path),
            "compared": len(rows), "failed": failed, "not_covered": sorted(unknown), "largest_difference": max(r["difference"] for r in rows),
            "rows": rows}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Audit the published experiment statistics.")
    parser.add_argument("--experiments", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        prepare_output(args.out)
        result = run(args.experiments)
    except (InputError, OSError, KeyError, json.JSONDecodeError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2
    write_json(args.out / "cross_audit.json", result)
    print(f"{result['verdict']}: {result['compared']} published values, {len(result['failed'])} differ, "
          f"largest difference {result['largest_difference']:.2e}, not covered {result['not_covered'] or 'none'}")
    return 0 if result["verdict"] == PASS else 1


if __name__ == "__main__":
    sys.exit(main())
