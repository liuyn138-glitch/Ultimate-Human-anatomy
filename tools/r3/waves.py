"""Read all registered runs, re-check the native ledgers, and report separately from time stepping."""
import argparse
from pathlib import Path

import numpy as np

from hh.pulse.__main__ import digest
from hh.pulse.boileau import MANIFEST, acquire
from hh.pulse.cases import matrix, case_key, load_window, read, write
from hh.pulse.physics import protocol, require, CONFIG
from hh.pulse.solver import volume_account, require_conservation
from .benchmarks import pulse_benchmark, b_comparison
from .branch import study_c
from .common import study
from .metrics import csv_table, digest as array_digest
from .phase import record
from .origins import primary_table


def ledger(cfg, raw, out):
    record = read(raw/"inputs.json")
    end = read(raw/"run.json")
    require(record["configuration"] == digest(CONFIG) and record["manifest"] == digest(MANIFEST),
            "changed protocol")
    require(not end["blocked"] and not record["blocked"] and
            end["status"] == {case_key(*j): "computed" for j in matrix(cfg)}, "incomplete run")
    expected = {f.name: digest(f) for f in (CONFIG.parents[2]/"hh/pulse").glob("*.py")}
    require(expected == record["modules"], "different solver modules")
    require([list(j) for j in matrix(cfg)] == record["jobs"], "job list mismatch")
    cycles, cases, sampled = [], [], []
    for job in matrix(cfg):
        name = case_key(*job)
        report = read(raw/name/"record.json")
        w = load_window(raw, *job)
        actual = volume_account(w.trace, w.receipts, w.load.cap)
        require(actual == w.diagnostics["volume"] and w.trace.shape == (w.diagnostics["steps"]+1, 9),
                "native receipt mismatch")
        require(np.isfinite(w.state).all() and w.state[0].min() > 0 and np.isfinite(w.frames).all(),
                "bad final state")
        history = report["history"]
        require(history and report["key"] == name and history[-1] == w.diagnostics and
                [d["cycle"] for d in history] == list(range(1, len(history)+1)), "cycle sequence")
        for row in history:
            require_conservation(row["volume"], cfg["solver"])
            for component in ("pipe", "bed", "total"):
                base = row["volume"][component]
                cycles.append(dict(job=name, cycle=row["cycle"], component=component,
                                   steps=row["steps"], dt_s=row["dt_s"], closure=row["closure"],
                                   max_cfl=row["max_cfl"], max_bc=row["max_bc_scaled"],
                                   max_drag_dt=row["max_drag_dt"], min_area_m2=row["min_area_m2"],
                                   max_mach=row["max_cell_mach"], max_iterations=row["max_iterations"],
                                   absolute_input_m3=row["volume"]["absolute_input_m3"],
                                   **{k+"_m3": v for k, v in base["m3"].items()},
                                   **{k+"_rel": v for k, v in base["relative"].items()}))
        for row in report["samples"]:
            for component in ("pipe", "bed", "total"):
                sampled.append(dict(job=name, component=component, dt_s=row["dt_s"], intervals=row["intervals"],
                                    **row[component]))
        cases.append(dict(name=name, scenario=job[0], cells=job[1], dt_divisor=job[2],
                          cycles=len(report["history"]), steps_per_window=w.diagnostics["steps"],
                          dt_s=w.dt, fields_sha256=array_digest(w.trace), receipts_sha256=array_digest(w.receipts),
                          frames_sha256=array_digest(w.frames), state_sha256=array_digest(w.state),
                          tube=report["tube"], load=report["load"]))
    csv_table(out/"ledgers.csv", cycles)
    csv_table(out/"sampled.csv", sampled)
    extrema = {key: max(abs(r[key]) for r in cycles) for key in ("step_rel", "prefix_rel", "final_rel",
               "l1_rel", "max_cfl", "max_bc", "max_mach", "max_iterations", "max_drag_dt")}
    return dict(jobs=cases, run_inputs=record, max_abs=extrema,
                total_steps=sum(r["steps"] for r in cycles if r["component"] == "total"),
                windows=len(cycles)//3, min_area_m2=min(r["min_area_m2"] for r in cycles))


def aggregate(raw, data, out):
    cfg = protocol()
    out.mkdir(parents=True)
    acquire(data, download=False)
    stats = ledger(cfg, raw, out)
    write(out/"manifest.json", stats)
    a = pulse_benchmark(cfg, raw, data, out)
    write(out/"A.json", a)
    b = b_comparison(cfg, raw, data, out)
    write(out/"B.json", b)
    branch = study_c(cfg, raw, out)
    write(out/"C.json", branch)
    phase = record(cfg, raw, out)
    write(out/"phase.json", phase)
    common = study(cfg, out)
    write(out/"common.json", common)
    ledger_ok = all(stats["max_abs"][key] <= cfg["solver"][limit] for key, limit in
                    (("prefix_rel", "prefix_relative"), ("step_rel", "step_relative"),
                     ("final_rel", "volume_relative")))
    criteria = dict(registered_matrix=len(stats["jobs"]) == len(matrix(cfg)), conservation=ledger_ok,
                    no_reflection=a["A-dry"]["checks"]["spurious_reflection"],
                    transit=a["A-dry"]["checks"]["transit"],
                    peak=a["A-dry"]["checks"]["peak_loss_paper"],
                    damping=a["A-wet"]["checks"]["viscous_asymptote"],
                    carotid_local=all(b["checks"]["local_RMS_percent"].values()),
                    reflection=all(item["passed"] for item in branch["echoes"]),
                    small_signal=all(item["passed"] for item in branch["small"]+[branch["smaller"]]),
                    two_pressures=all(r["pass_clean"] and r["single"]["rank"] == 1 and
                                      r["double"]["rank"] == 2 for r in common["trials"]))
    rows, _ = primary_table(data)
    unshifted, = [r for r in rows if r["method"] == "timestamp" and r["offset_ms"] == 0]
    result = dict(local=criteria, carotid_printed=b["checks"]["printed_summary_percent"],
                  paper_table_iv_raw=unshifted,
                  paper_table_iv_all_within_rounding=unshifted["within_half_digit"] == unshifted["compared"],
                  clinical_validation=False)
    write(out/"checks.json", result)
    print(result, flush=True)
    return all(criteria.values())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("raw", "data", "out"):
        parser.add_argument("--"+field, type=Path, required=True)
    args = parser.parse_args()
    raise SystemExit(0 if aggregate(args.raw, args.data, args.out) else 1)
