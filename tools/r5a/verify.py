"""Offline evidence checks, independent of NumPy, SciPy, browser and animal inputs."""
import argparse
from hashlib import sha256
from pathlib import Path
import re
import subprocess

from hh.r5a import CFG, CHANNELS, CONFIG_HASH, MODELS, ROOT, encode, require, strict_load
from .exchange import read_csv
from .lab import DATA, OUTPUT, render

REPORT = ROOT/"reports/codex/r5a"
SUMS = REPORT/"SHA256SUMS"
SCOPE = ("hh/r5a/", "tools/r5a/", "examples/r5a/", "tests/test_r5a*.py",
         "docs/r5/", "reports/codex/r5a/")
SAFE = re.compile(r"^(?:(?:hh|tools|examples)/r5a/|docs/r5/|reports/codex/r5a/|tests/test_r5a)"
                  r"[a-zA-Z0-9._/-]+$")


def file_set():
    names = set()
    for pattern in SCOPE:
        if pattern.endswith("/"):
            files = (ROOT/pattern).rglob("*")
        else:
            files = ROOT.glob(pattern)
        for f in files:
            if f == SUMS or "__pycache__" in f.parts or f.suffix == ".pyc":
                continue
            require(not f.is_symlink(), "linked file")
            if f.is_file():
                names.add(f.relative_to(ROOT).as_posix())
    return names


def generate():
    paths = subprocess.check_output(["git", "ls-files", "-z", "--", *SCOPE], cwd=ROOT).decode().split("\0")
    paths = set(paths)-{"", SUMS.relative_to(ROOT).as_posix()}
    require(paths == file_set(), "stage all reviewed R5A files first")
    return "".join(sha256((ROOT/name).read_bytes()).hexdigest()+"  "+name+"\n"
                   for name in sorted(paths)).encode()


def verify_list(payload):
    expected = {}
    for row in payload.decode().splitlines():
        h, sep, name = row.partition("  ")
        require(sep and re.fullmatch("[0-9a-f]{64}", h) and SAFE.fullmatch(name) and
                ".." not in name and name not in expected, "unsafe or duplicate manifest entry")
        expected[name] = h
    actual = file_set()
    require(actual == set(expected) and len(actual) > 0, "unlisted or missing R5A artifact")
    for name in sorted(actual):
        require(sha256((ROOT/name).read_bytes()).hexdigest() == expected[name], "changed "+name)
    return len(actual)


def check_studies():
    count = {}
    for name in ("synthetic", "development", "ambiguity", "phase-control"):
        data = strict_load((DATA/(name+"-metrics.json")).read_bytes())
        require(encode(data) == encode(read_csv((DATA/(name+"-metrics.csv")).read_bytes())),
                "inconsistent exchange")
        count[name] = len(data)
        if name in ("synthetic", "development"):
            doc = strict_load((DATA/(name+"-index.json")).read_bytes())
            require(doc["metric_rows"] == len(data) and doc["config_sha256"] == CONFIG_HASH, "index")
            for f, info in doc["files"].items():
                require(Path(f).name == f, "not a result file")
                raw = (DATA/f).read_bytes()
                require(len(raw) == info["bytes"] and sha256(raw).hexdigest() == info["sha256"], f)
    synth = strict_load((DATA/"synthetic.json").read_bytes())
    require(set(synth["cases"]) == {"high", "low", "independent"}, "case list")
    trials = strict_load((DATA/"sweep.json").read_bytes())["trials"]
    s = CFG["synthetic"]
    c = s["challenge"]
    levels = {k: vals for k, vals in c.items() if type(vals) is list}
    levels["clean"] = [0]
    design = {(k, level, n+100+s["seed"]) for k, vals in levels.items()
              for level in vals for n in range(c["seeds"])}
    require(len(trials) == len(design) and {(x["factor"], x["level"], x["seed"]) for x in trials} == design,
            "incomplete or duplicate synthetic trial")
    require(all(x["status"] == "OK" for x in trials), "incomplete trial")
    phase_plan = (ROOT/"examples/r5a/phase-control.json").read_bytes()
    phase = strict_load((DATA/"phase-control.json").read_bytes())
    require(phase["config_sha256"] == CONFIG_HASH and
            phase["supplementary_sha256"] == sha256(phase_plan).hexdigest(), "phase plan")
    planned = strict_load(phase_plan)
    cases = phase["trials"]
    expect = {(k, level, seed) for k in planned["amplitude"] for level in planned["noise_fraction"]
              for seed in planned["seeds"]}
    require(len(cases) == len(expect) and
            {(r["condition"], r["noise_fraction"], r["seed"]) for r in cases} == expect,
            "phase experiment coverage")
    for r in cases:
        require(r["status"] == "OK" and set(r["channels"]) == set(CHANNELS) and
                all(all(r["leakage"][ch].values()) for ch in CHANNELS), "phase trial")
        valid = r["direction"]["D"] < 0 and r["noise_fraction"] != 0
        require(r["analytic_tie"] == (r["noise_fraction"] == 0) and r["strict_excluding_tie"] == valid and
                r["joint"] == (valid and r["tracking"] is True), "phase tie interpretation")
    groups = {(r["condition"], r["noise_fraction"]) for r in phase["summary"]}
    require(len(groups) == len(phase["summary"]) and groups == {(k, level) for k, level, _ in expect},
            "phase summary coverage")
    for g in phase["summary"]:
        part = [r for r in cases if r["condition"] == g["condition"] and
                r["noise_fraction"] == g["noise_fraction"]]
        require(g["planned"] == g["scored"] == len(part) and g["joint"] == sum(r["joint"] for r in part),
                "phase totals")
    attempts = {}
    groups_of_fits = {
        "fixtures": [r["training"] for case in synth["cases"].values() for r in case["channels"].values()],
        "sweep": [r["fit"] for r in trials],
        "phase-control": [dict(models={"RCR": ch["fit"]}) for r in cases for ch in r["channels"].values()],
    }
    for name, fits in groups_of_fits.items():
        count_failed = total = 0
        required = {"phase-control": {"RCR"}, "sweep": {"RCR", "delay"}, "fixtures": set(MODELS)}[name]
        for training in fits:
            require(set(training["models"]) >= required, "omitted fit")
            for model in required & {"RCR", "delay", "split", "inertia"}:
                row = training["models"][model]
                starts = row["starts"]
                require(len(starts) == CFG["fitting"]["starts"] and row["status"] == "OK", "start coverage")
                selected = starts[row["chosen"]]
                require(selected["accepted"] and selected["cost"] ==
                        min(t["cost"] for t in starts if t["accepted"]), "invalid chosen start")
                require(all(t["accepted"] or t.get("reason") for t in starts), "missing failure reason")
                total += len(starts)
                count_failed += sum(not t["accepted"] for t in starts)
        attempts[name] = dict(total=total, rejected=count_failed)
    require(all(v["value"] is None and v["reason"] for v in synth["failures"].values()) and
            len(synth["failures"]) == 8, "failure coverage")
    require(all(set(case["channels"]) == set(CHANNELS) for case in synth["cases"].values()), "missing channel")
    require(OUTPUT.read_bytes() == render(), "page differs from reviewed inputs")
    return dict(metric_rows=count, synthetic_trials=len(trials), phase_trials=len(cases), starts=attempts)


def evidence():
    folder = REPORT/"evidence"
    replay = strict_load((folder/"full-replay.json").read_bytes())
    digests = replay["receipt"]["identical"]
    require(replay["clean_before"] and replay["clean_after"] and replay["exit"] == 0 and
            replay["receipt"]["complete"] and not replay["receipt"]["mismatched"] and len(digests) == 10,
            "missing full replay evidence")
    for name, digest in digests.items():
        require(Path(name).name == name, "wrong output path")
        # The historical HTML predates the phase panel. Its two offline
        # runs are compared to each other below. All nine earlier data files persist.
        if name != OUTPUT.name:
            require(sha256((DATA/name).read_bytes()).hexdigest() == digest, "different historical data")
    fresh = strict_load((folder/"direct-replay.json").read_bytes())
    r = fresh["receipt"]
    require(fresh["clean_before"] and fresh["clean_after"] and fresh["fresh_venv"] and
            fresh["exit"] == 0 and r["complete"] and r["identical"] == digests and not r["mismatched"] and
            r["page_inputs"] == {"synthetic": "this_run", "development": "frozen_aggregates"} and
            r["external_record_read"] is False and r["config_sha256"] == CONFIG_HASH, "direct replay")
    retest = strict_load((folder/"direct-browsers.json").read_bytes())
    require(retest["checkout"] == fresh["checkout"] and retest["non_screen_fields_equal"] and
            retest["input"] == "this_run", "unmatched browser replay")
    for k in ("chrome", "edge"):
        browser = strict_load((folder/(k+".json")).read_bytes())
        check = strict_load((folder/(k+"-check.json")).read_bytes())
        require(retest["results"][k]["check.json"]["sha256"] ==
                sha256((folder/(k+"-check.json")).read_bytes()).hexdigest(), "different browser metrics")
        require(browser["html_sha256"] == check["page"] == digests[OUTPUT.name] and
                browser["offline"] and not browser["errors"] and not browser["external"] and
                check["status"] == "OK" and check["downloads"] == len(browser["files"]) == 22 and
                check["live_metrics"] == 2352 and check["waveform_readouts"] == 84 and
                len(browser["geometry"]) == 25 and check["max_scaled_difference"] < 1.e-10, "browser evidence")
        for image in browser["screens"]:
            if k == "chrome":
                require(re.fullmatch("[a-z]+", image["name"]), "bad screenshot name")
                png = (REPORT/"figures"/(image["name"]+".png")).read_bytes()
                require(sha256(png).hexdigest() == image["sha256"], "screenshot changed")
    access = strict_load((ROOT/"examples/r5a/access.json").read_bytes())
    require(all(access[k] is False for k in ("confirmation_fetch", "confirmation_read", "development_fetch",
                                            "development_read")), "records must stay closed")
    suite_results(folder, fresh["checkout"], "direct-suite.json", "case-inventory.json")
    latest = strict_load((folder/"final-replay.json").read_bytes())
    result = latest["receipt"]
    require(latest["clean_before"] and latest["clean_after"] and latest["fresh_venv"] and latest["exit"] == 0
            and result["complete"] and not result["mismatched"] and result["external_record_read"] is False
            and result["page_inputs"] == r["page_inputs"] and result["config_sha256"] == CONFIG_HASH,
            "incomplete final replay")
    files = result["identical"]
    require(set(files) == set(digests) | {"phase-control.json", "phase-control-metrics.json",
                                         "phase-control-metrics.csv"} and len(files) == 13, "final file list")
    for name, digest in files.items():
        path = OUTPUT if name == OUTPUT.name else DATA/name
        require(sha256(path.read_bytes()).hexdigest() == digest, "different final replay")
    for k in ("chrome", "edge"):
        browser = strict_load((folder/("final-"+k+".json")).read_bytes())
        check = strict_load((folder/("final-"+k+"-check.json")).read_bytes())
        require(browser["html_sha256"] == check["page"] == files[OUTPUT.name] and
                browser["offline"] and not browser["errors"] and not browser["external"] and
                check["status"] == "OK" and check["downloads"] == len(browser["files"]) == 22 and
                check["live_metrics"] == 2352 and check["waveform_readouts"] == 84 and
                check["phase_metrics"] == 100 and check["records"] == 5352 and
                check["historical_table_lookups"] == 740 and len(browser["geometry"]) == 25 and
                check["max_scaled_difference"] < 1.e-10, "final browser evidence")
        require({d["name"] for d in browser["screens"]} ==
                {"lab", "offset", "narrow", "contrast", "phase", "phasephone"}, "missing view")
        if k == "chrome":
            for image in browser["screens"]:
                png = (REPORT/"figures/final"/(image["name"]+".png")).read_bytes()
                require(sha256(png).hexdigest() == image["sha256"], "changed final screenshot")
    pdf = strict_load((folder/"final-print.json").read_bytes())
    require(pdf["sha256"] == sha256((REPORT/"HealthHub-R5A.pdf").read_bytes()).hexdigest() and
            pdf["embedded_truetype"] and pdf["pages"] == pdf["bookmarks"] == 9, "report")
    return suite_results(folder, latest["checkout"], "final-suite.json", "final-inventory.json")


def suite_results(folder, checkout, suite_name, cases_name):
    cases = strict_load((folder/cases_name).read_bytes())
    suite = strict_load((folder/suite_name).read_bytes())
    require(cases["checkout"] == suite["checkout"] == checkout and
            suite["clean_before"] and suite["clean_after"], "inconsistent test evidence")
    table = {}
    for key in ("tests", "validation", "viewer"):
        ids = cases["suites"][key]
        command = suite["commands"][key]
        passed = set(ids["passed"])
        blocked = set(ids.get("blocked_by_error", []))
        require(command["log_sha256"] == ids["log_sha256"] and passed and
                len(passed) == len(ids["passed"]) and not passed & blocked, "test identity")
        if key == "viewer":
            require(any(row.endswith(" pass "+str(len(passed))) for row in command["summary"]), "viewer")
        else:
            require(command["ran"] == command["passed"] + len(command["skipped"]) and
                    len(passed) == command["passed"] and ids["skipped"] == command["skipped"] and
                    len(blocked) == command.get("unexecuted", 0) and
                    command["ran"]+len(blocked) == command.get("expected", command["ran"]), "test totals")
        require((command["exit"] == 0) == (not blocked and not command.get("errors")), "test exit")
        table[key] = dict(exit=command["exit"], passed=len(passed), skipped=len(ids["skipped"]),
                          not_run=len(blocked), errors=command.get("errors", []))
    return table


def main():
    ap = argparse.ArgumentParser(allow_abbrev=False)
    ap.add_argument("--prepare", type=Path, help="Maintainer only, write new manifest to a fresh file")
    args = ap.parse_args()
    checks = check_studies()
    checks["observed_suites"] = evidence()
    if args.prepare:
        body = generate()
        verify_list(body)
        with args.prepare.open("xb") as writer:
            writer.write(body)
    else:
        checks["verified_files"] = verify_list(SUMS.read_bytes())
    print(encode(dict(artifacts="VERIFIED", gate="CLOSED", confirmation=False, **checks)).decode(), end="")


if __name__ == "__main__":
    main()
