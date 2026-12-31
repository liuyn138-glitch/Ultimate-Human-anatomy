"""Rebuild the pinned Windows numerical study, then audit the independent archive windows."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import verify

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=5, choices=range(1, 17))
    parser.add_argument("--data", type=Path)
    parser.add_argument("--wheelhouse", type=Path)
    parser.add_argument("--node-archives", type=Path)
    parser.add_argument("--chrome", type=Path)
    parser.add_argument("--supplement-only", action="store_true",
                        help="Only run the window and RMS supplement in this preconfigured NumPy environment")
    args = parser.parse_args()
    out = args.out.resolve()
    if out.exists():
        parser.error("choose an unused output path")
    if args.supplement_only and not args.data:
        parser.error("the supplement needs --data")
    out.mkdir(parents=True)
    env = dict(os.environ, PYTHONNOUSERSITE="1", PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1",
               OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1", OMP_NUM_THREADS="1")
    for key in ("PYTHONPATH", "PYTHONHOME", "NODE_OPTIONS", "NUMBA_DISABLE_JIT"):
        env.pop(key, None)
    tic = time.perf_counter()
    state = dict(status="INCOMPLETE", stages=[], supplement_only=args.supplement_only,
                 scope="reproduction of recorded research, no clinical or release verdict")

    def call(name, *command):
        print("BEGIN", name, flush=True)
        start = time.perf_counter()
        with (out/(name+".log")).open("xb") as log:
            child = subprocess.run(command, cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT)
        item = dict(name=name, exit=child.returncode, seconds=round(time.perf_counter()-start, 3))
        state["stages"].append(item)
        print(item, flush=True)
        verify.need(child.returncode == 0, "see "+name+".log")

    try:
        study = out/"study"
        data = args.data.resolve() if args.data else study/"inputs"
        python = sys.executable
        if not args.supplement_only:
            options = []
            for key in ("data", "wheelhouse", "chrome", "node_archives"):
                value = getattr(args, key)
                if value is not None:
                    options.extend(["--"+key.replace("_", "-"), value.resolve()])
            call("bootstrap", python, "-m", "tools.r3.bootstrap", "--out", study,
                 "--workers", str(args.workers), *options)
            python = study/"venv/Scripts/python.exe"
            call("evidence", python, "-S", HERE/"verify.py", "--replay", study/"replay")
            state["numerical_record"] = verify.digest(study/"replay/replay.json")
            state["checkout"] = verify.read(study/"replay/replay.json").get("vcs")
        call("record_controls", python, "-S", HERE/"verify_controls.py")
        verify.need(verify.read(out/"record_controls.log") == verify.read(HERE/"evidence/record-controls.json"),
                    "evidence controls differ")
        call("window_controls", python, "-S", HERE/"window_controls.py")
        call("windows", python, "-S", HERE/"window_audit.py", "--data", data, "--out", out/"windows")
        call("rms_controls", python, HERE/"rms_controls.py")
        call("rms", python, HERE/"rms_audit.py", "--data", data, "--out", out/"rms")
        artifacts = {f.name: verify.digest(f) for folder in ("windows", "rms") for f in (out/folder).iterdir()}
        state["supplement"] = artifacts
        expected = {f.name: verify.digest(f) for f in (HERE/"windows").iterdir() if f.is_file()}
        verify.need(artifacts == expected and len(expected) == 6, "archive supplement differs")
        state["status"] = "PASS"
    except Exception as exc:
        state.update(status="FAIL", error=type(exc).__name__)
        print(exc, file=sys.stderr)
    finally:
        state.update(seconds=round(time.perf_counter()-tic, 3))
        with (out/"review.json").open("x", encoding="utf-8", newline="\n") as handle:
            json.dump(state, handle, sort_keys=True, indent=2, allow_nan=False)
            handle.write("\n")
    print(state["status"], "see review.json")
    return 0 if state["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
