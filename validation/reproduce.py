"""Run every available verification stage and collect the evidence in one directory.

    python validation/reproduce.py --out build/claude/full-01

Optional prerequisites add stages; without them the stage is recorded as BLOCKED,
never as passed:

    --candidate DIR   files of one release (atlas, GLB, .blend, tables, checksums)
    --sources DIR     official BodyParts3D archive and tables, if the release lacks them
    --experiments F   examples/experiments.json written by the primary
    --bpy PYTHON      interpreter with bpy 5.3 for the .blend inspection
    --svzerod PYTHON  interpreter with svzerod for the third-party cross-check
    --svoned FILE     svOneDSolver executable for the third-party check of the artery
    --ct DIR          public CT volumes written by ct_fetch.py (needs SciPy)
    --vmtk PYTHON     interpreter with vmtk for the third-party check of the lumen (needs --ct)
    --viewer          Node tests, build check and browser tests (needs npm ci, playwright)

Independent stages run in parallel. Exit status 1 if any stage fails.

The verdict speaks only for the stages that ran. Readiness is COMPLETE only if
every stage ran, none is incomplete and no unit test was skipped.
"""

from __future__ import annotations

import argparse
import importlib.util
import os
import platform
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import primary_driver
from check import FAIL, PASS, prepare_output, write_json
from dataset import InputError, sha256

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def script(name: str, *arguments: object) -> list[str]:
    return [sys.executable, str(HERE / name), *map(str, arguments)]


def plan(args: argparse.Namespace) -> tuple[dict[str, tuple], dict[str, str]]:
    """Stages as name -> (command, extra environment, statuses by exit code)."""
    out, primary = args.out.resolve(), ["--with-primary"] if primary_driver.available(ROOT) else []
    normal = {0: PASS}
    stages: dict[str, tuple] = {
        "audit": (script("check.py", "--csv", ROOT / "examples/renal.csv", "--summary", ROOT / "examples/summary.json", "--out", out / "audit"), {}, normal),
        "convergence": (script("convergence.py", "--out", out / "convergence", *primary), {}, normal),
        "experiments": (script("experiments.py", "--out", out / "experiments", *primary), {}, normal),
        "faults": (script("fault_injection.py", "--out", out / "faults"), {}, normal),
        "identifiability": (script("identifiability.py", "--out", out / "identifiability"), {}, normal),
        "r1": (script("regulation_study.py", "--out", out / "r1"), {}, normal),
        "r2": (script("bayes_study.py", "--out", out / "r2"), {}, normal),
    }
    environment = {"HEALTHHUB_BPY": str(args.bpy)} if args.bpy else {}
    for module in sorted(p.stem for p in HERE.glob("test_*.py")):
        stages[f"unit/{module}"] = ([sys.executable, "-m", "unittest", "discover", "-s", str(HERE), "-p", f"{module}.py"], environment, normal)
    blocked: dict[str, str] = {}
    published = args.experiments or ROOT / "examples/experiments.json"
    if published.is_file():
        stages["cross_audit"] = (script("cross_audit.py", "--experiments", published, "--out", out / "cross_audit"), {}, normal)
    else:
        blocked["cross_audit"] = "BLOCKED_ASSET: examples/experiments.json not supplied"
    if importlib.util.find_spec("numpy"):
        stages["r3"] = (script("artery_study.py", "--out", out / "r3"), {}, normal)
        if args.svoned:
            stages["svoned"] = (script("crosscheck_svoned.py", "--solver", args.svoned.resolve(), "--out", out / "svoned"), {}, normal)
        else:
            blocked["svoned"] = "BLOCKED_TOOL: svOneDSolver not supplied"
    else:
        blocked["r3"] = blocked["svoned"] = "BLOCKED_TOOL: NumPy not installed"
    if not importlib.util.find_spec("scipy"):
        blocked["r4"] = "BLOCKED_TOOL: SciPy not installed"
    elif not args.ct:
        blocked["r4"] = "BLOCKED_ASSET: CT volumes not supplied, see ct_fetch.py"
    else:
        stages["r4"] = (script("lumen_study.py", "--ct", args.ct.resolve(), "--out", out / "r4"), {}, normal)
    if args.vmtk and args.ct:
        stages["vmtk"] = ([str(args.vmtk), str(HERE / "crosscheck_vmtk.py"), "--ct", str(args.ct.resolve()), "--courses", str(ROOT / "reports/claude/results/r4_courses.json"), "--out", str(out / "vmtk")], {}, normal)
    else:
        blocked["vmtk"] = "BLOCKED_TOOL: VMTK or CT volumes not supplied"
    if args.svzerod:
        stages["svzerod"] = ([str(args.svzerod), str(HERE / "crosscheck_svzerod.py"), "--out", str(out / "svzerod")], {}, normal)
    else:
        blocked["svzerod"] = "BLOCKED_TOOL: svZeroDSolver not supplied"
    if args.viewer:
        npm, viewer = "npm.cmd" if os.name == "nt" else "npm", {"cwd": str(ROOT / "viewer")}
        glb = args.candidate / "renal.glb" if args.candidate else None
        asset = ["--asset", str(glb.resolve())] if glb and glb.is_file() else []
        stages["viewer/build"] = ([npm, "run", "-s", "check"], viewer, normal)
        stages["viewer/unit"] = ([npm, "test", "-s"], viewer, normal)
        stages["viewer/browser"] = ([npm, "run", "-s", "test:browser", "--", "--out", str(out / "browser.json"), "--shots", str(out / "screenshots"), *asset], viewer, normal)
    else:
        blocked["viewer"] = "NOT_RUN: pass --viewer"
    return stages, blocked


def execute(item: tuple[str, tuple]) -> tuple[str, dict]:
    name, (command, extra, statuses) = item
    extra = dict(extra)
    folder = extra.pop("cwd", str(ROOT))
    started = time.monotonic()
    done = subprocess.run(command, cwd=folder, env={**os.environ, "PYTHONUTF8": "1", **extra}, capture_output=True, text=True, encoding="utf-8")
    text = done.stdout + done.stderr
    record = {"status": statuses.get(done.returncode, FAIL), "exit": done.returncode, "seconds": round(time.monotonic() - started, 1)}
    if name.startswith("unit/"):
        ran, skipped = re.search(r"Ran (\d+) test", text), re.search(r"skipped=(\d+)", text)
        record.update(tests=int(ran[1]) if ran else 0, skipped=int(skipped[1]) if skipped else 0)
    if record["status"] == FAIL:
        record["output"] = text.strip().splitlines()[-25:]
    return name, record


def readiness(results: dict[str, dict], blocked: dict[str, str]) -> tuple[str, list[str]]:
    """Whether the evidence is complete, and what is missing."""
    failed = [f"{name}: failed" for name, r in results.items() if r["status"] == FAIL]
    missing = [f"{name}: {reason}" for name, reason in blocked.items()]
    missing += [f"{name}: {r['status']}" for name, r in results.items() if r["status"] not in (PASS, FAIL)]
    missing += [f"{name}: {r['skipped']} tests skipped" for name, r in results.items() if r.get("skipped")]
    missing += [f"{name}: no test ran" for name, r in results.items() if name.startswith("unit/") and not r.get("tests")]
    return "FAILED" if failed else "INCOMPLETE" if missing else "COMPLETE", failed + missing


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Reproduce the full verification evidence.")
    parser.add_argument("--out", type=Path, required=True)
    for name in ("--candidate", "--sources", "--experiments", "--bpy", "--svzerod", "--svoned", "--ct", "--vmtk"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--viewer", action="store_true")
    args = parser.parse_args(argv)
    try:
        prepare_output(args.out)
    except InputError as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2
    stages, blocked = plan(args)
    # The browser stage measures time, so it runs after the parallel block.
    late = {k: stages.pop(k) for k in ("viewer/browser",) if k in stages}
    with ThreadPoolExecutor(max_workers=max(2, min(4, os.cpu_count() or 2))) as pool:
        results = dict(pool.map(execute, stages.items()))
    results.update(dict(map(execute, late.items())))

    out, scene = args.out.resolve(), None
    if args.candidate and args.bpy and (args.candidate / "renal.blend").is_file():
        scene = out / "scene.json"
        results["scene"] = execute(("scene", ([str(args.bpy), str(HERE / "blend_inspect.py"), "--blend", str(args.candidate / "renal.blend"),
                                               "--csv", str(ROOT / "examples/renal.csv"), "--out", str(scene)], {}, {0: PASS})))[1]
    else:
        blocked["scene"] = "BLOCKED: needs --candidate with renal.blend and --bpy"
    atlas = ["--candidate", args.candidate] if args.candidate else []
    atlas += ["--sources", args.sources] if args.sources else []
    atlas += ["--scene-report", scene] if scene and scene.is_file() else []
    results["atlas"] = execute(("atlas", (script("atlas_check.py", *atlas, "--out", out / "atlas"), {}, {0: PASS, 3: "INCOMPLETE"})))[1]

    failed = [name for name, r in results.items() if r["status"] == FAIL]
    ready, open_points = readiness(results, blocked)
    summary = {
        "schema": "healthhub.claude.reproduction.v1", "verdict": FAIL if failed else PASS, "failed": failed, "readiness": ready, "open": open_points,
        "python": platform.python_version(), "system": f"{platform.system()} {platform.machine()}",
        "inputs": {name: sha256(ROOT / name) for name in ("examples/renal.csv", "examples/summary.json")},
        "unit_tests": sum(r.get("tests", 0) for r in results.values()), "unit_tests_skipped": sum(r.get("skipped", 0) for r in results.values()),
        "stages": dict(sorted(results.items())), "not_run": blocked,
    }
    write_json(out / "reproduction.json", summary)
    for name, record in summary["stages"].items():
        print(f"{record['status']:11s} {name} ({record['seconds']} s)")
        for line in record.get("output", []):
            print("    " + line)
    for name, reason in blocked.items():
        print(f"{'—':11s} {name}: {reason}")
    print(f"{summary['verdict']}: {summary['unit_tests']} unit tests ({summary['unit_tests_skipped']} skipped) -> {args.out}")
    print(f"readiness {ready}" + (f", {len(open_points)} open: " + "; ".join(open_points) if open_points else ""))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
