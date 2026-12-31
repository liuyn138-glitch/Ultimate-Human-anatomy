"""Third-party cross-check of the continuous references with svZeroDSolver.

svZeroDSolver (SimVascular, BSD-3-Clause) is an unrelated C++ code using a
generalized-alpha time integrator. It is optional and is not a dependency of
check.py. Install it in its own environment:

    pip install git+https://github.com/SimVascular/svZeroDSolver
    python validation/crosscheck_svzerod.py --out build/claude/svzerod-01

Units are passed through unchanged (mmHg, mL, s); the solver is unit-agnostic.
Exit status: 0 pass, 1 disagreement, 3 svzerod is not installed.
"""

from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

from analytical_reference import fixed_total_flow_phasors, periodic_state, steady_fixed_total_flow, transfer_x
from check import FAIL, PASS, prepare_output, write_json
from dataset import InputError
from spec import CASES, DRIVE

STEPS = (60, 120, 240, 480)
CYCLES = 25            # start-up transients decay by exp(-CYCLES*T/tau) < 1e-33
TOTAL_FLOW = (18.0, 3.0)  # mean and amplitude of the prescribed total inflow, mL/s
LIMIT = 2e-3           # at 480 steps, mmHg or mL/s


def _samples(function, n: int) -> dict:
    times = [k / n for k in range(n + 1)]
    return {"t": times, "values": [function(t) for t in times]}


def _vessel(index: int, name: str, conditions: dict | None = None) -> dict:
    vessel = {"vessel_id": index, "vessel_name": name, "vessel_length": 1.0,
              "zero_d_element_type": "BloodVessel", "zero_d_element_values": {"R_poiseuille": 0.0}}
    if conditions:
        vessel["boundary_conditions"] = conditions
    return vessel


def _rcr(name: str, bed) -> dict:
    return {"bc_name": name, "bc_type": "RCR",
            "bc_values": {"Rp": bed.rp, "C": bed.c, "Rd": bed.rd, "Pd": DRIVE.pv}}


def _run(config: dict, n: int) -> dict[str, list[float]]:
    import svzerod
    config["simulation_parameters"] = {
        "number_of_cardiac_cycles": CYCLES, "number_of_time_pts_per_cardiac_cycle": n + 1,
        "output_variable_based": True, "output_all_cycles": False, "absolute_tolerance": 1e-11}
    frame = svzerod.simulate(config)
    return {name: list(group["y"])[-(n + 1):] for name, group in frame.groupby("name")}


def fixed_pressure(bed, n: int) -> dict[str, float]:
    drive = _samples(lambda t: DRIVE.pv + DRIVE.dp(t), n)
    result = _run({
        "boundary_conditions": [
            {"bc_name": "IN", "bc_type": "PRESSURE", "bc_values": {"t": drive["t"], "P": drive["values"]}}, _rcr("OUT", bed)],
        "junctions": [], "vessels": [_vessel(0, "branch", {"inlet": "IN", "outlet": "OUT"})],
    }, n)
    exact = [periodic_state(bed, DRIVE, k / n) for k in range(n + 1)]
    return {
        "pc_mmHg": max(abs(a - b.pc) for a, b in zip(result["pressure_c:OUT"], exact)),
        "qin_ml_s": max(abs(a - b.qin) for a, b in zip(result["flow:IN:branch"], exact)),
    }


def fixed_total_flow(beds: dict, n: int) -> dict[str, float]:
    """Common inlet with prescribed Q(t), one junction, two RCR branches."""
    mean, amplitude = TOTAL_FLOW
    inflow = _samples(lambda t: mean + amplitude * math.sin(DRIVE.omega * t), n)
    result = _run({
        "boundary_conditions": [{"bc_name": "IN", "bc_type": "FLOW", "bc_values": {"t": inflow["t"], "Q": inflow["values"]}},
                                _rcr("OUTL", beds["L"]), _rcr("OUTR", beds["R"])],
        "junctions": [{"junction_name": "J0", "junction_type": "NORMAL_JUNCTION", "inlet_vessels": [0], "outlet_vessels": [1, 2]}],
        "vessels": [_vessel(0, "trunk", {"inlet": "IN"}), _vessel(1, "left", {"outlet": "OUTL"}), _vessel(2, "right", {"outlet": "OUTR"})],
    }, n)
    dp_mean, split = steady_fixed_total_flow(beds, mean)
    dp_phasor, flows = fixed_total_flow_phasors(beds, complex(amplitude), DRIVE.omega)

    def wave(average: float, phasor: complex, k: int) -> float:
        angle = 2 * math.pi * k / n
        return average + phasor.real * math.sin(angle) + phasor.imag * math.cos(angle)

    errors = {}
    for side, name in (("L", "left"), ("R", "right")):
        errors[f"q_{side}_ml_s"] = max(abs(q - wave(split[side], flows[side], k)) for k, q in enumerate(result[f"flow:J0:{name}"]))
        bed = beds[side]
        pc = dp_phasor * transfer_x(bed, DRIVE.omega)
        mean_pc = DRIVE.pv + dp_mean * bed.rd / bed.total_resistance
        errors[f"pc_{side}_mmHg"] = max(abs(p - wave(mean_pc, pc, k)) for k, p in enumerate(result[f"pressure_c:OUT{side}"]))
    return errors


def study() -> dict:
    rows = []
    trials = [("fixed pressure, symmetric", lambda n: fixed_pressure(CASES["symmetric"]["L"], n)),
              ("fixed pressure, Rp x2", lambda n: fixed_pressure(CASES["left_rp_x2"]["L"], n)),
              ("fixed total flow, left Rp x2", lambda n: fixed_total_flow(CASES["left_rp_x2"], n))]
    for title, solve in trials:
        table = {n: solve(n) for n in STEPS}
        for quantity in table[STEPS[0]]:
            errors = [table[n][quantity] for n in STEPS]
            orders = [math.log2(a / b) for a, b in zip(errors, errors[1:])]
            rows.append({"experiment": title, "quantity": quantity, "steps": list(STEPS), "max_errors": errors,
                         "orders": orders, "status": PASS if errors[-1] < LIMIT and orders[-1] > 0.9 else FAIL})
    return {"schema": "healthhub.claude.svzerod.v1", "verdict": FAIL if any(r["status"] == FAIL for r in rows) else PASS,
            "limit_at_finest": LIMIT, "rows": rows}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Cross-check against svZeroDSolver.")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        import svzerod  # noqa: F401
    except ImportError:
        print("BLOCKED_TOOL: svzerod is not installed in this interpreter", file=sys.stderr)
        return 3
    try:
        prepare_output(args.out)
    except InputError as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2
    result = study()
    write_json(args.out / "svzerod.json", result)
    for r in result["rows"]:
        print(f"{r['status']} {r['experiment']:30s} {r['quantity']:11s} errors " + " ".join(f"{e:.2e}" for e in r["max_errors"])
              + " orders " + " ".join(f"{p:.2f}" for p in r["orders"]))
    print(result["verdict"])
    return 0 if result["verdict"] == PASS else 1


if __name__ == "__main__":
    sys.exit(main())
