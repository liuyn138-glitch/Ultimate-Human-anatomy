"""Third-party check of artery.py: run svOneDSolver on the carotid case.

    python validation/crosscheck_svoned.py --solver PATH/TO/OneDSolver --out build/claude/svoned-01

svOneDSolver (SimVascular) is a space-time finite element code. It uses the
momentum factor 4/3 of a parabolic profile, so artery.py is run with alpha = 4/3.
Its time stepping is first order: the difference must halve with the time step.
Exit status: 0 passed, 1 failed, 2 output exists, 3 solver missing.
"""

from __future__ import annotations

import argparse
import math
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path

import numpy as np

from artery import solve, steps_for
from artery_study import CAROTID_BED, CAROTID_PERIOD, CAROTID_VESSEL, carotid_inlet
from check import FAIL, PASS, prepare_output, write_json
from dataset import InputError

ELEMENTS, CYCLES = 126, 4
STEPS = (0.002, 0.001, 0.0005)


def deck(dt: float) -> str:
    """Input file in centimetre-gram-second units."""
    v, b, area = CAROTID_VESSEL, CAROTID_BED, CAROTID_VESSEL.area * 1e4
    table = "\n".join(f"{t:.10g} {carotid_inlet(t % CAROTID_PERIOD) * 1e6:.12g}" for t in np.linspace(0, CAROTID_PERIOD, 1101))
    return f"""MODEL cca_
NODE 0 0.0 0.0 0.0
NODE 1 0.0 0.0 {v.length * 100}
SEGMENT cca 0 {v.length * 100} {ELEMENTS} 0 1 {area:.15g} {area:.15g} 0.0 MAT1 NONE 0.0 0 0 RCR BED
DATATABLE BED LIST
0.0 {b.r1 * 1e-5:.12g}
0.0 {b.c * 1e5:.12g}
0.0 {b.r2 * 1e-5:.12g}
ENDDATATABLE
DATATABLE INLET LIST
{table}
ENDDATATABLE
MATERIAL MAT1 LINEAR {v.rho / 1000} {v.mu * 10} {v.p_ref * 10} {v.zeta} {v.beta * 10:.15g} 0.0 0.0
SOLVEROPTIONS {dt} 1 {round(CYCLES * CAROTID_PERIOD / dt)} 2 INLET FLOW 1.0e-8 1 1
OUTPUT TEXT
"""


def run(solver: Path, folder: Path, dt: float) -> dict[str, np.ndarray]:
    folder.mkdir()
    (folder / "cca.in").write_text(deck(dt), encoding="ascii")
    done = subprocess.run([str(solver), "cca.in"], cwd=folder, capture_output=True, text=True, timeout=600)
    if done.returncode:
        raise RuntimeError(f"svOneDSolver failed: {done.stdout[-400:]}{done.stderr[-400:]}")
    p, q = np.loadtxt(folder / "cca_cca_pressure.dat") * 0.1, np.loadtxt(folder / "cca_cca_flow.dat") * 1e-6
    half = ELEMENTS // 2
    return {"p_in": p[0], "p_mid": p[half], "p_out": p[-1], "q_mid": q[half], "q_out": q[-1]}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Compare artery.py with svOneDSolver.")
    parser.add_argument("--solver", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    solver = args.solver.resolve()
    if not solver.is_file():
        print("BLOCKED_TOOL: svOneDSolver not found", file=sys.stderr)
        return 3
    try:
        prepare_output(args.out)
    except InputError as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2
    with ThreadPoolExecutor(3) as pool:
        others = list(pool.map(lambda dt: run(solver, args.out / f"dt-{dt}", dt), STEPS))
    v = replace(CAROTID_VESSEL, alpha=4 / 3)
    n = steps_for(v, ELEMENTS, CAROTID_PERIOD)
    own = solve(v, CAROTID_BED, cells=ELEMENTS, dt=CAROTID_PERIOD / n, steps=CYCLES * n, flow=carotid_inlet)
    rows, ok = [], True
    for key in others[0]:
        percent, series = [], []
        for dt, other in zip(STEPS, others):
            # Coarse sample times only, so that all three runs are compared at the same instants.
            stride = round(STEPS[0] / dt)
            y = other[key][::stride]
            t = STEPS[0] * np.arange(len(y))
            keep = (t >= (CYCLES - 1) * CAROTID_PERIOD) & (t < CYCLES * CAROTID_PERIOD - STEPS[0])
            series.append(y[keep])
            percent.append(float(100 * np.abs(np.interp(t[keep], own.time, getattr(own, key)) - y[keep]).max() / np.abs(y[keep]).max()))
        limit = 2 * series[2] - series[1]  # first-order extrapolation to dt = 0
        remaining = float(100 * np.abs(np.interp(t[keep], own.time, getattr(own, key)) - limit).max() / np.abs(limit).max())
        ok &= percent[0] > percent[1] > percent[2] and percent[2] < 0.5 and remaining < percent[2]
        if key.startswith("p"):
            ok &= 1.6 < percent[0] / percent[1] < 2.4 and 1.6 < percent[1] / percent[2] < 2.4
        rows.append({"quantity": key, "largest_difference_percent": percent, "after_extrapolation_percent": remaining})
        print(f"{key:6s} " + "  ".join(f"{x:.3f}%" for x in percent) + f"  -> {remaining:.3f}%")
    status = PASS if ok else FAIL
    write_json(args.out / "svoned.json", {"schema": "healthhub.claude.svoned.v1", "verdict": status, "time_steps_s": STEPS, "elements": ELEMENTS, "alpha": 4 / 3,
                                          "rule": "每次时间步减半，差值下降，压力之差减半（比值 1.6–2.4）；最小步长时小于 0.5%；外推到零步长后更小", "rows": rows})
    print(status)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
