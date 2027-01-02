"""One offline command for the audit of 2027-01-02.

    python validation/reproduce_audit.py --out build/claude/audit-20270102 [--forecast] [--replay] [--r3-checkout DIR]

Always: contract tests, strict R4 records, R5A review. --forecast repeats the released R5B
evaluation, about 13 minutes on four cores. --replay first repeats the R5A synthetic study of
the main branch and compares it trial by trial, about one minute. --r3-checkout is a checkout
of the R3 revision under review and needs Numba. Needs NumPy and SciPy. Nothing uses the network or a recording.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
TESTS = ("test_record_access", "test_bayes", "test_boileau", "test_r4_records", "test_r5a_review", "test_forecast", "test_candidate_evaluation")


def execute(name: str, *commands: list, out: Path) -> dict:
    """Run commands in order until one fails."""
    start, lines, status = time.time(), [], "PASS"
    for command in commands:
        done = subprocess.run([sys.executable, *map(str, command)], cwd=ROOT, capture_output=True, text=True, env={**os.environ, "OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1"})
        lines += (done.stdout + done.stderr).splitlines()
        if done.returncode:
            status = "FAIL"
            break
    (out / f"{name}.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    skipped = next((int("".join(filter(str.isdigit, x.split("skipped=")[1]))) for x in lines if "skipped=" in x), 0)
    return {"stage": name, "status": status, "skipped": skipped, "seconds": round(time.time() - start, 1), "last_lines": lines[-3:]}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--forecast", action="store_true")
    parser.add_argument("--replay", action="store_true")
    parser.add_argument("--r3-checkout", type=Path)
    args = parser.parse_args(argv)
    if args.out.exists():
        print("the output folder must be new", file=sys.stderr)
        return 2
    args.out.mkdir(parents=True)
    out = args.out.resolve()
    jobs = {name: [["-m", "unittest", "discover", "-s", HERE, "-p", f"{name}.py"]] for name in TESTS}
    jobs["r4_records"] = [[HERE / "r4_records.py"]]
    review = [HERE / "r5a_review.py", "--out", out / "r5a"]
    jobs["r5a_review"] = [["-m", "hh.r5a", "synthetic", "--out", out / "r5a-replay", "--workers", "2"], [*review, "--replay", f"this machine={out / 'r5a-replay'}"]] if args.replay else [review]
    open_points = {} if args.replay else {"R5A replay": "NOT_RUN: pass --replay"}
    if args.r3_checkout and importlib.util.find_spec("numba") is None:      # plain Python would need hours
        open_points["r3_review"] = "BLOCKED_TOOL: Numba not installed"
    elif args.r3_checkout:
        jobs["r3_review"] = [[HERE / "r3_review.py", "--checkout", args.r3_checkout.resolve(), "--out", out / "r3"]]
    else:
        open_points["r3_review"] = "NOT_RUN: pass --r3-checkout"
    if not args.forecast:
        open_points["r5b"] = "NOT_RUN: pass --forecast"
    open_points["candidate"] = "PENDING: no Codex R5B candidate; see candidate_rounds.py"
    if not shutil.which("node"):
        open_points["JavaScript"] = "BLOCKED_TOOL: node not found"
    with ThreadPoolExecutor(3) as pool:
        rows = list(pool.map(lambda job: execute(job[0], *job[1], out=out), jobs.items()))
    if args.forecast:                                      # uses all cores, so it runs alone
        rows.append(execute("r5b", [HERE / "forecast_study.py", "--out", out / "r5b", "--withheld", ROOT / "reports/claude/results/r5b_withheld.json"], [HERE / "forecast_summary.py", out / "r5b", "--check"], out=out))
    open_points.update({r["stage"]: f"{r['skipped']} tests skipped" for r in rows if r["skipped"]})
    failed = [r["stage"] for r in rows if r["status"] == "FAIL"]
    (out / "audit.json").write_text(json.dumps({"schema": "healthhub.claude.audit-run.v1", "verdict": "FAIL" if failed else "PASS", "stages": rows, "open": open_points}, indent=1) + "\n", encoding="utf-8")
    for r in rows:
        print(f"{r['status']:5}{r['stage']} ({r['seconds']} s)")
    for name, reason in open_points.items():
        print(f"open {name}: {reason}")
    print("FAIL: " + ", ".join(failed) if failed else "PASS for the stages that ran; open points are not approvals")
    return int(bool(failed))


if __name__ == "__main__":
    sys.exit(main())
