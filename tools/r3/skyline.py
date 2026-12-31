"""Recheck a captured linear system and compare local third-party builds. No vendor imports."""
import argparse
import csv
from hashlib import sha256
import io
import json
from pathlib import Path
import re

import numpy as np
from scipy.linalg import lu_factor, lu_solve, solve_banded

DEFAULT = Path(__file__).resolve().parents[2]/"reports/codex/r3/failures/skyline-matrix.csv"
MATRIX = "c1110f81cd7cc5ee7fa4a76c6dd05f9572dc284f16f990bcd3b82c16a39cc592"
SOURCE = "0fe54f74826632571f4eb98c2132426c5245084d"
# Fixed upstream pivot rejection threshold in the experiment, in its original CGS scaling.
EPSILON = 1e-10


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def assemble(raw, n):
    """Decode the captured skyline. Diagonal rows hold the diagonal and RHS."""
    a = np.zeros((n, n), float)
    b = np.empty(n, float)
    seen, first = set(), list(range(n))
    for si, sj, u, l in csv.reader(io.StringIO(raw.decode("ascii"))):
        i, j = int(si), int(sj)
        require(0 <= i <= j < n and (i, j) not in seen, "index")
        seen.add((i, j))
        a[i, j] = float(u)
        if i == j:
            b[i] = float(l)
        else:
            a[j, i] = float(l)
        first[j] = min(first[j], i)
    require(all((i, j) in seen for j in range(n) for i in range(first[j], j+1)), "incomplete skyline")
    require(np.isfinite(a).all() and np.isfinite(b).all() and np.max(np.abs(b)) > 0, "nonfinite or zero RHS")
    return a, b, first, len(seen)


def largest(x):
    return float(np.max(np.abs(x)))


def rejection(a, first):
    """Elementary Doolittle column update in binary64, no pivoting and no fused operations.
    Return at the first small diagonal. Never use partially factored entries as an LU solve.
    """
    m = a.tolist()
    for j, lo in enumerate(first):
        for i in range(lo, j+1):
            start = max(first[i], lo)
            upper, lower = 0., 0.
            for k in range(start, i):
                upper += m[i][k]*m[k][j]
                lower += m[j][k]*m[k][i]
            m[i][j] -= upper
            if i != j:
                m[j][i] = (m[j][i]-lower)/m[i][i]
        if abs(m[j][j]) < EPSILON:
            return dict(index=j, pivot=m[j][j], threshold=EPSILON)
    return None


def recover(path=DEFAULT):
    raw = path.read_bytes().replace(b"\r\n", b"\n")
    require(sha256(raw).hexdigest() == MATRIX, "wrong matrix")
    a, b, first, rows = assemble(raw, 254)
    n = len(b)
    lu, piv = lu_factor(a)
    x = lu_solve((lu, piv), b)
    # A second, independent LAPACK driver, band storage + restricted partial pivoting.
    w = max(i-j for i, j in enumerate(first))
    band = np.zeros((2*w+1, n))
    r, c = np.nonzero(a)
    band[w+r-c, c] = a[r, c]
    y = solve_banded((w, w), band, b)
    err = largest(a@x-b)/largest(b)
    second = largest(a@y-b)/largest(b)
    rel = largest(x-y)/largest(x)
    require(max(err, second, rel) < 1e-10, "pivoted verification failed")
    return dict(sha256_lf=MATRIX, size=n, rows=rows, half_bandwidth=w,
                cond2_original_scaling=float(np.linalg.cond(a)), dense_row_interchanges=int(sum(piv != np.arange(n))),
                increment_max=largest(x), rhs_max=largest(b), dense_inf_residual_over_rhs=err,
                banded_inf_residual_over_rhs=second, banded_vs_dense_relative_inf=rel,
                unfused_unpivoted_first_rejection=rejection(a, first))


def local(folder):
    """Optional extension for the named local builds. Never run or import the other checkout."""
    def text(p):
        return (folder/p).read_text("utf-8")

    def stage(run):
        return folder/("cloud-svone-"+run)

    deck = "dt-0.0005/cca.in"
    h = digest(stage("01")/deck)
    logs = [text("cloud-svone-01.log")]
    for i in (1, 2, 3):
        root = folder/"sv-repeat-04"/str(i)
        require(digest(root/"cca.in") == h, "different deck")
        logs.append((root/"solver.log").read_text("utf-8"))
    for log in logs:
        require("Calculated a NaN for the residual." in log and
                re.findall(r"Time = ([0-9.]+), Mass", log)[-1] == "2.351", "failure mismatch")
    trace = text("sv-instrument-09/trace.log")
    require(digest(folder/"sv-instrument-09/cca.in") == h and recover(folder/"sv-instrument-09/linear.csv")
            and "DECOMPOSITION status=0" in trace, "capture mismatch")
    idx, val, eps = re.findall(r"REJECT PIVOT (\d+) val=(\S+) eps=(\S+)", trace)[0]
    delta = re.search(r"CHECK 4703 iter=0 increment .* peak (\S+)", trace)
    bad = re.search(r"CHECK 4703 iter=1 rhsPre bad (\d+)", trace)
    require(abs(float(val)) < float(eps) == EPSILON, "diagnostic did not reject")
    runs = {"01": "04", "02": "06", "03": "11", "04": "10"}
    info, comparison = {}, []
    for run, binary in runs.items():
        item = json.loads(text(f"cloud-svone-{run}.json"))
        item.update(binary=binary, binary_sha256=digest(folder/f"OneDSolver-{binary}.exe"))
        require(item["exit"] == (1 if run == "01" else 0), "exit status")
        if run != "01":
            require(digest(stage(run)/deck) == h, "wrong fine input")
            report = json.loads((stage(run)/"svoned.json").read_bytes())
            require(report["verdict"] == "PASS" and report["elements"] == 126 and report["alpha"] == 4/3
                    and report["time_steps_s"] == [.002, .001, .0005] and len(report["rows"]) == 5, "scope")
            item.update(versus_cloud_solver_percent=report["rows"])
        info[run] = item
    for dt in (.002, .001, .0005):
        sub = "dt-"+str(dt)
        keys = {digest(stage(r)/sub/"cca.in") for r in runs}
        require(len(keys) == 1, "input mismatch")
        row = dict(dt_s=dt, input_sha256=keys.pop())
        for label, units in (("pressure", "Pa"), ("flow", "m3_s")):
            files = [stage(r)/sub/f"cca_cca_{label}.dat" for r in ("02", "03", "04")]
            values = [np.loadtxt(p)*(.1 if label == "pressure" else 1e-6) for p in files]
            require(all(a.shape == (127, round(4.4/dt)+1) and np.isfinite(a).all() for a in values), "shape")
            base, guard, other = values
            row[label] = dict(samples_per_build=base.size, units=units, file_sha256=[digest(p) for p in files],
                              guard_vs_base_max_abs=largest(guard-base), sparse_vs_base_max_abs=largest(other-base),
                              sparse_vs_base_relative_inf=largest(other-base)/largest(base))
        comparison.append(row)
    return dict(source=SOURCE, alpha=4/3, vendor_modelling_scope="third-party checks of PR20 only",
                unchanged_skyline=dict(repeated_nan=len(logs), last_completed_s=2.351, input_sha256=h),
                capture=dict(binary_sha256=digest(folder/"OneDSolver-09.exe"), step=4703, iteration=0,
                             zero_based_index=int(idx), pivot=float(val), threshold=float(eps), status=0,
                             increment_max_as_printed=float(delta[1]), nonfinite_next_rhs=int(bad[1])),
                builds=info, full_fields=comparison)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--matrix", type=Path, default=DEFAULT)
    p.add_argument("--local", type=Path, help="Also digest the original local solver tree")
    p.add_argument("--out", type=Path)
    args = p.parse_args()
    report = dict(matrix=recover(args.matrix))
    if args.local:
        report["runs"] = local(args.local)
    data = json.dumps(report, sort_keys=True, indent=2, ensure_ascii=False, allow_nan=False)
    if args.out:
        with args.out.open("x", encoding="utf-8", newline="\n") as f:
            print(data, file=f)
    else:
        print(data)


if __name__ == "__main__":
    main()
