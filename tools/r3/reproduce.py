"""Run the complete R3 numerical and offline page workflow, always into a new directory."""
import argparse
from hashlib import sha256
from importlib import metadata
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import time
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parents[2]
EX = ROOT/"examples/r3"
PAGE = "HealthHub-Pulse-Wave.html"
MODULES = ("numpy", "scipy", "Pillow", "vtk", "numba", "llvmlite", "psutil")
LIMITS = ("MKL_NUM_THREADS", "OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS")
STAGES = ("minimal", "tests", "solve", "waves", "timing", "origins", "independent", "sensors",
          "sensor_audit", "lab", "browser", "exports")


class Blocked(Exception):
    pass


def demand(test, message):
    if not test:
        raise ValueError(message)


def read(path):
    return json.loads(path.read_bytes())


def dump(path, doc):
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(doc, stream, sort_keys=True, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def retrieve(directory, row, fetch):
    name, url = row["name"], row["url"]
    if not (re.fullmatch(r"[0-9A-Za-z._-]+", name) and name not in {".", ".."} and
            re.fullmatch(r"https://ndownloader\.figshare\.com/files/[0-9]+", url)):
        raise Blocked("unexpected source")
    target = directory/name
    if fetch and not target.exists():
        # Three attempts on transient HTTPS errors, no retries on content mismatch.
        for attempt in range(3):
            try:
                with urllib.request.urlopen(url, timeout=90) as src:
                    if urllib.parse.urlsplit(src.geturl()).scheme != "https":
                        raise Blocked("insecure redirect")
                    data = src.read(row["bytes"]+1)
                break
            except OSError as e:
                if attempt == 2:
                    raise Blocked("download failed "+name) from e
        if len(data) != row["bytes"] or sha256(data).hexdigest() != row["sha256"]:
            raise Blocked("download checksum "+name)
        with target.open("xb") as stream:
            stream.write(data)
    if not (target.is_file() and target.stat().st_size == row["bytes"] and digest(target) == row["sha256"]):
        raise Blocked("missing or invalid "+name)
    return row["sha256"]


def inputs(path, fetch):
    if fetch:
        path.mkdir(parents=True, exist_ok=True)
    rows = [item for item in read(EX/"inputs.json")["files"] if item["role"] == "input"]
    rows.append(read(EX/"origins.json")["secondary_input"])
    return {r["name"]: retrieve(path, r, fetch) for r in rows}


def vcs():
    git = shutil.which("git")
    if not git:
        return None
    def call(args):
        return subprocess.run([git, *args], cwd=ROOT, text=True, capture_output=True)
    head = call(["rev-parse", "--verify", "HEAD"])
    if head.returncode or not re.fullmatch("[0-9a-f]{40}", head.stdout.strip()):
        return None
    status = call(["status", "--porcelain", "--untracked-files=normal"])
    return dict(head=head.stdout.strip(), clean=status.returncode == 0 and not status.stdout)


def stage(name, cmd, out, report):
    import psutil
    print("START", name, flush=True)
    start = time.perf_counter()
    peak = 0
    with (out/(name+".log")).open("xb") as stream:
        p = subprocess.Popen(cmd, cwd=ROOT, stdout=stream, stderr=subprocess.STDOUT)
        try:
            child = psutil.Process(p.pid)
        except psutil.NoSuchProcess:
            child = None
        while p.poll() is None:
            try:
                if child:
                    rss = sum(i.memory_info().rss for i in [child, *child.children(recursive=True)])
                    peak = max(peak, rss)
            except psutil.Error:
                pass  # A worker can exit between snapshots.
            try:
                p.wait(timeout=.45)
            except subprocess.TimeoutExpired:
                pass
    stamp = dict(name=name, exit=p.returncode, seconds=round(time.perf_counter()-start, 3),
                 sampled_child_tree_peak_RSS_bytes=peak)
    report["stages"].append(stamp)
    dump(out/(name+".stage.json"), stamp)
    print(stamp, flush=True)
    demand(p.returncode == 0, "stage failed "+name)


def evidence(out, report, exact):
    minimal, full = [read(out/(name+".json")) for name in STAGES[:2]]
    demand(full["ids"] == minimal["ids"] and full["success"] and minimal["success"] and
           full["count"] == full["passed"] == len(full["ids"]) > 0 and
           not full["skipped"] and not full["failed"] and not minimal["failed"] and
           minimal["passed"]+len(minimal["skipped"]) == minimal["count"] and
           minimal["no_site"] and not full["no_site"], "unit evidence")
    demand([s["name"] for s in report["stages"] if s["exit"] == 0] == list(STAGES), "stage evidence")
    checks = read(out/"waves/checks.json")
    clock = read(out/"timing/timing.json")
    independent = read(out/"independent/independent.json")
    sensors = read(out/"sensors/sensors.json")
    demand(sensors["designs"] == len(sensors["rows"]) == 46 and sensors["exploratory"] and
           sensors["trials"] == (sensors["designs"]-sensors["deficient"])*sensors["repeats"], "sensor trials")
    report["exploratory_sensors"] = {k: sensors[k] for k in ("plan_sha256", "designs", "trials", "deficient",
                                     "failed_trials", "failed_clean", "exits_at_bound", "total_starts",
                                     "successful_starts")}
    survey = read(out/"sensors/verification.json")
    demand(survey["checked_noisy"]+sensors["failed_trials"] == sensors["trials"] and
           survey["checked_clean"]+sensors["failed_clean"]+sensors["deficient"] == sensors["designs"],
           "sensor objective verification")
    browser = read(out/"browser/browser.json")
    export = read(out/"exports.json")
    result = digest(out/"lab"/PAGE)
    report.update(tests={k: dict(count=x["count"], passed=x["passed"], skipped=len(x["skipped"]))
                         for k, x in (("full", full), ("minimal", minimal))},
                  numerical=checks, browser_groups=len(browser["tests"]), rows=export["rows"],
                  same_as_distributed=digest(EX/PAGE) == result, html_sha256=result)
    demand(len(checks["local"]) == 10 and all(v is True for v in checks["local"].values()) and
           not checks["clinical_validation"] and len(independent["jobs"]) == 40 and
           independent["decisions"]["consistent"] == 1260, "numerical coverage")
    demand(clock["all_time_offsets_isolated"] and clock["n_datasets"] == 24*clock["repeats"] and
           len(clock["series"]) == 24 and clock["repeats"] == read(EX/"study.json")["clock"]["repeat"],
           "clock coverage")
    demand(export["html"] == browser["page"] == result == read(out/"lab/lab.json")["html_sha256"]
           and browser["status"] == export["status"] == "PASS" and export["unchanged"], "HTML evidence")
    if exact:
        demand(report["same_as_distributed"], "different HTML bytes")
    folders = ("waves", "timing", "origins", "independent", "sensors", "lab")
    made = [f for name in folders for f in sorted((out/name).iterdir()) if f.suffix in {".csv", ".json", ".html"}]
    report["artifacts"] = {f.relative_to(out).as_posix(): digest(f) for f in made}

def replay(args, out, report):
    for key in LIMITS:
        os.environ[key] = "1"
    os.environ.update(PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")
    os.environ.pop("PYTHONPATH", None)
    os.environ.pop("PYTHONHOME", None)
    os.environ.pop("NUMBA_DISABLE_JIT", None)
    try:
        report["versions"] = {name: metadata.version(name) for name in MODULES}
    except metadata.PackageNotFoundError as e:
        raise Blocked("missing "+e.name) from e
    node = shutil.which("node")
    if not node:
        raise Blocked("Node required")
    if args.chrome:
        os.environ["HH_CHROMIUM"] = str(args.chrome.resolve(strict=True))
    elif not os.environ.get("HH_CHROMIUM") and sys.platform == "win32":
        for key in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
            dest = Path(os.environ.get(key, ""))/"Google/Chrome/Application/chrome.exe"
            if dest.is_file():
                os.environ["HH_CHROMIUM"] = str(dest.resolve())
                break
    probe = subprocess.run([node, "-e", "require.resolve('playwright')"], cwd=ROOT, capture_output=True)
    if probe.returncode:
        raise Blocked("Playwright required")
    data, raw = args.data.resolve(), out/"solve"
    report["inputs"] = inputs(data, args.fetch)
    report["registered_config"] = digest(EX/"study.json")
    report["outside_registered_analysis"] = digest(EX/"origins.json")
    py = sys.executable
    commands = {
        "minimal": [py, "-S", "-m", "tools.r3.test_run", out/"minimal.json"],
        "tests": [py, "-m", "tools.r3.test_run", out/"tests.json"],
        "solve": [py, "-m", "hh.pulse", "solve", "--workers", str(args.workers),
                  "--data", data, "--out", raw],
        "waves": [py, "-m", "tools.r3.waves", "--data", data, "--raw", raw, "--out", out/"waves"],
        "timing": [py, "-m", "tools.r3.timing", "--out", out/"timing"],
        "origins": [py, "-m", "tools.r3.origins", "--raw", raw, "--data", data, "--out", out/"origins"],
        "independent": [py, "-m", "tools.r3.independent", "--raw", raw, "--waves", out/"waves",
                        "--out", out/"independent"],
        "sensors": [py, "-m", "tools.r3.sensor_trials", "--independent", out/"independent",
                    "--workers", str(args.workers), "--out", out/"sensors"],
        "sensor_audit": [py, "-m", "tools.r3.sensor_audit", "--sensors", out/"sensors",
                         "--out", out/"sensors/verification.json"],
        "browser": [node, "tools/r3/browser.cjs", out/"lab"/PAGE, out/"browser"],
    }
    src = ["--raw", raw, "--waves", out/"waves", "--clocks", out/"timing", "--origins", out/"origins",
           "--independent", out/"independent", "--sensors", out/"sensors"]
    commands["lab"] = [py, "-m", "tools.r3.lab", *src, "--out", out/"lab"]
    commands["exports"] = [py, "-m", "tools.r3.exports", *src, "--web", out/"browser", "--lab", out/"lab",
                           "--out", out/"exports.json"]
    for name in STAGES:
        stage(name, commands[name], out, report)
    evidence(out, report, args.exact)
    report["end_vcs"] = vcs()
    demand(not report["vcs"] or report["end_vcs"]["head"] == report["vcs"]["head"], "source changed")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--data", type=Path, default=Path("build/inputs"))
    p.add_argument("--workers", type=int, default=5, choices=range(1, 17))
    p.add_argument("--fetch", action="store_true", help="Download missing pinned files over HTTPS")
    p.add_argument("--exact", action="store_true", help="Also require byte-identical HTML on the pinned platform")
    p.add_argument("--chrome", type=Path, help="Override HH_CHROMIUM or Playwright defaults")
    args = p.parse_args()
    out = args.out.resolve()
    if out.exists():
        p.error("choose a new output directory")
    out.mkdir(parents=True)
    tic = time.perf_counter()
    report = dict(schema="healthhub.r3.reproduction.v1", status="INCOMPLETE", stages=[], vcs=vcs(),
                  python=platform.python_version(), system=platform.system(), arch=platform.machine(),
                  logical_cpus=os.cpu_count(), workers=args.workers, math_threads=1, exact=args.exact,
                  scope="registered local numerical checks, supplementary audit and offline page, no release verdict")
    try:
        replay(args, out, report)
        report["status"] = "PASS"
    except Blocked as exc:
        report.update(status="BLOCKED", reason=str(exc))
    except Exception as exc:
        report.update(status="FAIL", reason=type(exc).__name__)
        print("error", exc, file=sys.stderr)
    finally:
        report["seconds"] = round(time.perf_counter()-tic, 3)
        report["sampled_child_tree_peak_RSS_bytes"] = max(
            (item["sampled_child_tree_peak_RSS_bytes"] for item in report["stages"]), default=0)
        dump(out/"replay.json", report)
    print(report["status"], report.get("reason", ""), "see replay.json")
    return {"BLOCKED": 3, "PASS": 0}.get(report["status"], 1)


if __name__ == "__main__":
    raise SystemExit(main())
