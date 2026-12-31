"""Read-only verification of the R3 research record. No scientific recomputation or network."""
import argparse
from collections import Counter
import csv
import hashlib
import json
import math
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
EX = ROOT / "examples/r3"
TESTED = "ed9c3bc40fc8d1802b2714f2a7fe1d49b379f781"
STAGES = ("minimal tests solve waves timing origins independent sensors sensor_audit "
          "lab browser exports").split()


def need(ok, why):
    if not ok:
        raise ValueError(why)


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def invalid(number):
    raise ValueError("nonfinite value " + number)


def read(path):
    return json.loads(path.read_bytes(), parse_constant=invalid)


def records(name):
    with (HERE / "results" / name).open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream, strict=True))


def check_files():
    entries = {}
    for row in (HERE / "SHA256SUMS").read_text("utf-8").splitlines():
        h, sep, name = row.partition("  ")
        path = (ROOT / name).resolve(strict=True)
        need(sep and re.fullmatch(r"[a-f0-9]{64}", h) and path.is_relative_to(ROOT)
             and path.relative_to(ROOT).as_posix() == name and name not in entries,
             "bad manifest entry")
        need(digest(path) == h, "checksum mismatch " + name)
        entries[name] = h
        if path.suffix == ".json":
            read(path)
    for directory in (HERE, EX, ROOT / "tools/r3", ROOT / "hh/pulse", ROOT / "docs/r3"):
        for f in directory.rglob("*"):
            if f.is_file() and "__pycache__" not in f.parts and f != HERE / "SHA256SUMS":
                need(f.relative_to(ROOT).as_posix() in entries, "missing from manifest " + f.name)
    return len(entries)


def inventory(full, minimal, old=None):
    names = full["ids"]
    need(len(set(names)) == len(names) > 0 and names == minimal["ids"], "different test inventory")
    for x in [full, minimal] + ([] if old is None else [old]):
        need(x["success"] and not x["failed"] and x["count"] == len(names) and x["ids"] == names
             and x["passed"] == len(names)-len(x["skipped"]) and set(x["skipped"]) <= set(names)
             and x["no_site"] == (x is minimal) and (x is minimal or not x["skipped"]), "test counts")
    return {k: dict(count=x["count"], passed=x["passed"], skipped=len(x["skipped"]))
            for k, x in (("full", full), ("minimal", minimal))}


def stage_list(x):
    need(x["status"] == "PASS" and [i["name"] for i in x["stages"]] == STAGES and
         all(i["exit"] == 0 for i in x["stages"]) and x["same_as_distributed"], "incomplete replay")


def ledger(study, comparison):
    x = read(HERE / "results/manifest.json")
    settings = study["solver"]
    rows = records("ledgers.csv")
    expected = {(j["name"], k, part): j["steps_per_window"] for j in x["jobs"]
                for k in range(1, j["cycles"] + 1) for part in ("pipe", "bed", "total")}
    need(len(rows) == len(expected) == x["windows"] * 3, "ledger coverage")
    for r in rows:
        key = (r["job"], int(r["cycle"]), r["component"])
        need(expected.pop(key, None) == int(r["steps"]), "unexpected cycle or component")
        den = float(r["absolute_input_m3"])
        need(0 < den < math.inf and 0 < float(r["min_area_m2"]) and
             float(r["max_bc"]) <= settings["bc_scaled_abs"] and
             float(r["max_cfl"]) <= settings["fail_cfl"], "invalid state")
        for kind, bound in (("step", "step_relative"), ("final", "volume_relative"),
                            ("prefix", "prefix_relative"), ("l1", None)):
            v = float(r[kind+"_rel"])
            need(math.isfinite(v) and math.isclose(v, float(r[kind+"_m3"])/den, rel_tol=1e-13)
                 and (bound is None or abs(v) <= settings[bound]), "ledger " + kind)
    need(not expected and sum(int(r["steps"]) for r in rows if r["component"] == "total")
         == x["total_steps"], "step count")
    need(set(comparison["raw_sha256"]) == {j["name"]+"/trace.npz" for j in x["jobs"]}, "raw list")
    for name, h in x["run_inputs"]["modules"].items():
        need(digest(ROOT / "hh/pulse" / name) == h, "solver module " + name)
    for field in ("final_rel", "prefix_rel", "step_rel", "l1_rel"):
        need(max(abs(float(r[field])) for r in rows) == x["max_abs"][field], "maximum " + field)
    return x["total_steps"]


def decisions(study):
    limits = study["decision"]
    keys, counts = set(), Counter()
    for r in records("decision.csv"):
        key = tuple(r[n] for n in ("L_mm", "rp_old", "f_Hz", "x_over_L", "output", "lag_bound_ms"))
        angle = abs(float(r["phase_0D_minus_1D_deg"]))
        uncertainty = 0.36 * float(r["f_Hz"]) * float(r["lag_bound_ms"])
        ratio = float(r["gain_ratio_0D_over_1D"])
        need(key not in keys and 0 <= angle <= 180 and 0 < ratio < math.inf, "repeated or bad decision")
        keys.add(key)
        if abs(ratio-1) > limits["gain_relative"] or angle-uncertainty > limits["phase_deg"]:
            choice = "1D"
        elif angle+uncertainty <= limits["phase_deg"]:
            choice = "0D"
        else:
            choice = "ambiguous"
        need(choice == r["decision"], "decision " + repr(key))
        counts[choice] += 1
    need(len(keys) == read(HERE / "results/independent.json")["decisions"]["consistent"], "ODE count")
    return dict(counts)


def sensor_summary(replay, comparison):
    results = read(HERE / "sensors/sensors.json")
    audit = read(HERE / "sensors/verification.json")
    need(results["plan_sha256"] == digest(EX / "sensors.json") and
         all(results[k] == v for k, v in replay["exploratory_sensors"].items()), "sensor plan")
    complete = [r for r in results["rows"] if r["rank"] == r["n"]]
    need(len(results["rows"]) == results["designs"] == len(complete) + results["deficient"] and
         {r["key"]+".json": r["estimates_sha256"] for r in complete} == comparison["estimate_sha256"]
         and sum(r["noisy"]["successful"] for r in complete) == audit["checked_noisy"]
         == results["trials"]-results["failed_trials"], "trial coverage")
    for name in ("total_starts", "successful_starts"):
        need(sum(r["noisy"][name] for r in complete) == results[name], "optimizer accounting")
    return results["total_starts"]-results["successful_starts"]


def page_evidence(replay, comparison, browser, exports):
    need(browser["page"] == exports["html"] == replay["html_sha256"] and
         browser["status"] == exports["status"] == "PASS" and not browser["errors"]
         and not browser["external_requests"] and exports["unchanged"], "browser evidence")
    need({k: v["sha256"] for k, v in browser["downloads"].items()} == comparison["downloads_sha256"]
         and len(browser["tests"]) == replay["browser_groups"]
         and sum(v["rows"] for v in browser["downloads"].values()) == replay["rows"]
         == exports["rows"], "browser outputs")
    need(len({exports["checks"][k]["physics_sha256"] for k in
              ("high-sync", "high-plus5", "high-fractional")}) == 1, "physical state changed")


def crosscheck(folder, x, comp):
    fresh = read(folder / "replay.json")
    stage_list(fresh)
    need(inventory(read(folder / "tests.json"), read(folder / "minimal.json")) == x["tests"],
         "different tests")
    for key in ("inputs", "artifacts", "numerical", "registered_config", "exploratory_sensors", "html_sha256"):
        need(fresh[key] == x[key], "replay differs " + key)
    for name, h in x["artifacts"].items():
        need(digest(folder / name) == h, "replay artifact " + name)
    for prefix, name in (("solve", "raw"), ("sensors/individual", "estimate"), ("browser", "downloads")):
        for f, h in comp[name+"_sha256"].items():
            need(digest(folder / prefix / f) == h, "replay differs " + f)
    page_evidence(x, comp, read(folder / "browser/browser.json"), read(folder / "exports.json"))
    need(digest(folder / "exports.json") == digest(HERE / "platform/exports.json"), "export comparison")
    return fresh.get("vcs")


def verify(folder=None):
    files = check_files()
    x = read(HERE / "evidence/replay.json")
    comp = read(HERE / "evidence/comparison.json")
    stage_list(x)
    need(x["vcs"] == x["end_vcs"] == dict(head=TESTED, clean=True) and comp["reference_source"] == TESTED,
         "reference checkout")
    need(inventory(*(read(HERE / "evidence" / (k+".json")) for k in ("tests", "minimal", "full931")))
         == x["tests"], "reported test coverage")
    need(x["registered_config"] == digest(EX / "study.json") and
         x["numerical"] == read(HERE / "results/checks.json"), "protocol or results")
    for name, h in x["artifacts"].items():
        part, file = name.split("/")
        directory = EX if file.endswith(".html") else HERE / {"lab": "platform", "sensors": "sensors"}.get(part, "results")
        need(digest(directory / file) == h, "reference artifact " + name)
    b = read(HERE / "platform/browser.json")
    page_evidence(x, comp, b, read(HERE / "platform/exports.json"))
    for name, h in b["screenshots"].items():
        need(digest(HERE / "platform" / name) == h == comp["screenshots"][name]["local_sha256"],
             "screenshot " + name)
    for version in ("931", "952"):
        v = read(HERE / ("regression/vtk-"+version+".json"))
        need(v["status"] == "PASS" and all(m["selected_error"] < 1e-10 and m["max_rel_V"] < 1e-10
             and m["max_abs_angle_deg"] < 1e-8 for m in v["meshes"].values()), "VTK " + version)
    study = read(EX / "study.json")
    return dict(scope="record integrity only", files=files, tests=x["tests"], steps=ledger(study, comp),
                linear_decisions=decisions(study), failed_noisy_starts=sensor_summary(x, comp),
                published_rms=x["numerical"]["carotid_printed"], clinical=x["numerical"]["clinical_validation"],
                paper_table=x["numerical"]["paper_table_iv_all_within_rounding"], csv_rows=x["rows"],
                compared_replay=folder is not None, compared_checkout=crosscheck(folder, x, comp) if folder else None)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--replay", type=Path, help="Optional existing replay directory for strict byte comparison")
    try:
        print(json.dumps(verify(parser.parse_args().replay), sort_keys=True, indent=2, allow_nan=False))
    except (OSError, ValueError, KeyError, TypeError, csv.Error) as exc:
        sys.exit("record check failed: " + str(exc))
