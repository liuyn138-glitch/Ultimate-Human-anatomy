"""Independent index reconstruction and exact common-denominator test (docs/r3/RMS.md)."""
import argparse
import csv
from decimal import Decimal, localcontext
from fractions import Fraction as F
from hashlib import sha256
import io
import json
import math
from pathlib import Path
from zipfile import ZipFile

import numpy as np

ROOT = Path(__file__).resolve().parent
CONFIG = ROOT.parents[2]/"examples/r3"
HALF = F(1, 200)
FIELDS = ("p", "q", "dr", "dp")


def require(ok, issue):
    if not ok:
        raise ValueError(issue)


def load(path):
    return json.loads(path.read_bytes(), parse_float=Decimal)


def group_sum(values):
    # Pairwise addition keeps very large rational denominators from growing too early.
    while len(values) > 1:
        tail = [values[-1]] if len(values) % 2 else []
        values = [x+y for x, y in zip(values[::2], values[1::2])] + tail
    return values[0]


def sum_sq(raw, ref, pressure):
    if pressure:
        return 10000*group_sum([((a-b)/b)**2 for a, b in zip(raw, ref, strict=True)])
    return 10000*group_sum([(a-b)**2 for a, b in zip(raw, ref, strict=True)])/max(ref)**2


def interval(S, r):
    require(r > HALF and S > 0, "undefined RMS bounds")
    return S/(r+HALF)**2, S/(r-HALF)**2


def overlap(ranges):
    left = max(a for a, _ in ranges)
    right = min(b for _, b in ranges)
    return left, right, max(math.ceil(left), 1), math.floor(right)


def render(x):
    with localcontext() as ctx:
        ctx.prec = 30
        return str(Decimal(x.numerator)/Decimal(x.denominator))


def read_raw(directory, item, specs):
    data = (directory/item["name"]).read_bytes()
    require(sha256(data).hexdigest() == item["sha256"], "input hash")
    tables = {}
    with ZipFile(io.BytesIO(data)) as archive:
        for key in [*specs, "3D"]:
            leaf = "/NumData/"+key+".txt"
            filename, = [f for f in archive.namelist() if f.endswith(leaf)]
            b = archive.read(filename)
            require(sha256(b).hexdigest() == item["members"][filename], "member digest")
            numeric = np.loadtxt(io.BytesIO(b))
            times = np.rint(1000*numeric[:, 0]).astype(int)
            require(np.all(np.diff(times) == 1) and np.max(abs(times-1000*numeric[:, 0])) < 1e-6, "bad times")
            require(times[0] == int(key == "DCG"), "first sample")
            strings = [line.split() for line in b.decode("ascii").splitlines() if line.strip()]
            require(len(strings) == len(times), "row count")
            tables[key] = numeric, strings
    return tables


def recompute(observed, reference):
    peak = reference.max(axis=0)
    trough = reference.min(axis=0)
    divisor = np.broadcast_to(peak, reference.shape).copy()
    divisor[:, 0] = reference[:, 0]
    errors = (observed-reference)/divisor
    bottom = peak.copy()
    bottom[0] = trough[0]
    return {"SYS": 100*(observed.max(axis=0)-peak)/peak,
            "DIAS": 100*(observed.min(axis=0)-trough)/bottom,
            "RMS": 100*np.linalg.norm(errors, axis=0)/np.sqrt(len(errors)),
            "MAX": 100*np.max(abs(errors), axis=0)}


def previous():
    data = {}
    with (ROOT/"windows/values.csv").open(encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            tag = (r["benchmark"], r["method"], r["scheme"], int(r["cycles_back"]),
                   int(r["offset_ms"]), r["mode"], r["quantity"], r["metric"])
            require(tag not in data, "duplicate decimal result")
            data[tag] = r
    missing = {(x["benchmark"], x["method"], x["scheme"], x["cycles_back"], x["offset_ms"], x["mode"])
               for x in load(ROOT/"windows/audit.json")["missing"]}
    return data, missing


def audit(directory):
    spec = load(CONFIG/"origins.json")
    b, = [v for v in load(CONFIG/"inputs.json")["files"] if v["name"].startswith("Benchmark2_")]
    original, missing = previous()
    original_n, absent_n = len(original), len(missing)
    max_error = 0.
    result, all_bounds, incomplete = [], [], []
    for name, item in (("carotid", b), ("aorta", spec["secondary_input"])):
        expected = spec["paper"][name]["values_pct"]
        n = spec[name]["n"]
        raw = read_raw(directory, item, expected)
        reference, tokens = raw.pop("3D")
        require(len(tokens) == n, "incomplete comparator")
        ys = [[F(row[j+1]) for row in tokens] for j in range(4)]
        groups = {(back, mode): [] for back in (0, 1) for mode in ("circular", "contiguous")}
        for scheme, (numeric, text) in raw.items():
            for back in (0, 1):
                t0 = spec[name]["base_ms"]-back*n
                for method in ("row", "timestamp"):
                    pos = t0 if method == "row" else int(np.searchsorted(numeric[:, 0], t0/1000-1e-12))
                    for shift in spec[name]["origins_ms"]:
                        for mode in ("contiguous", "circular"):
                            tag = (name, method, scheme, back, shift, mode)
                            relative = np.arange(n) + shift
                            idx = pos+(relative % n if mode == "circular" else relative)
                            if max(idx) >= len(numeric):
                                require(tag in missing, "unexpected missing sample")
                                missing.remove(tag)
                                continue
                            t = int(round(numeric[idx[0], 0]*1000))
                            vals = recompute(numeric[idx, 1:], reference[:, 1:])
                            for metric, numbers in vals.items():
                                for j, k in enumerate(FIELDS):
                                    old = original.pop((*tag, k, metric))
                                    r = F(expected[scheme][k][metric])
                                    d = abs(numbers[j]-float(old["computed_pct"]))
                                    require(int(old["first_ms"]) == t and d <= 1e-9 and
                                            (abs(numbers[j]-float(r)) <= .005) ==
                                            (abs(F(old["delta_pp"])) <= HALF), "index or metric differs")
                                    max_error = max(max_error, float(d))
                                    if method == "row" and shift == spec[name]["candidate_ms"] and metric == "RMS":
                                        groups[(back, mode)].append((scheme, idx, j, r, numbers[j]))
        for (back, mode), entries in sorted(groups.items()):
            tag = dict(benchmark=name, cycles_back=back, mode=mode, n=n, shift=spec[name]["candidate_ms"])
            if len(entries) != 24:
                incomplete.append(dict(**tag, available_rms=len(entries)))
                continue
            terms = []
            for scheme, indices, col, r, calc in entries:
                table = raw[scheme][1]
                x = [F(table[m][col+1]) for m in indices]
                S = sum_sq(x, ys[col], col == 0)
                lo, hi = interval(S, r)
                check_rms = math.sqrt(float(S/n))
                require(abs(check_rms-calc) <= 1e-9 and (lo <= n <= hi) == (abs(calc-float(r)) <= .005),
                        "rational and numerical RMS disagree")
                record = dict(**tag, scheme=scheme, quantity=FIELDS[col], printed_pct=str(float(r)),
                              standard_pct=check_rms, interval_count_pct=math.sqrt(float(S/(n-1))),
                              d_min=render(lo), d_max=render(hi), accepts_n=lo <= n <= hi,
                              accepts_n_minus_one=lo <= n-1 <= hi)
                all_bounds.append(record)
                terms.append((lo, hi, record))
            lo, hi, first, last = overlap([(a, b) for a, b, _ in terms])
            left_source = max(terms, key=lambda z: z[0])[2]
            right_source = min(terms, key=lambda z: z[1])[2]
            def label(row):
                return row["scheme"]+"."+row["quantity"]
            result.append(dict(**tag, common_min=render(lo), common_max=render(hi),
                        min_source=label(left_source), max_source=label(right_source),
                        empty=lo > hi, least_positive_integer=first if first <= last else None,
                        greatest_integer=last if first <= last else None,
                        n_count=sum(v["accepts_n"] for _, _, v in terms),
                        n_minus_one_count=sum(v["accepts_n_minus_one"] for _, _, v in terms),
                        gained=[label(v) for _, _, v in terms if not v["accepts_n"] and v["accepts_n_minus_one"]],
                        lost=[label(v) for _, _, v in terms if v["accepts_n"] and not v["accepts_n_minus_one"]]))
    require(not original and not missing and original_n+16*absent_n == 4608, "missing cross-check")
    return (dict(compared=original_n, gaps_confirmed=absent_n, max_abs_diff_pp=max_error, exploratory=True,
                 units="percent errors, denominator dimensionless, rational tests with decimal display",
                 complete=result, incomplete=incomplete), all_bounds)


def write_outputs(directory, out):
    summary, rows = audit(directory)
    out.mkdir(parents=True)
    with (out/"denominators.json").open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(summary, stream, allow_nan=False, sort_keys=True, indent=2)
        stream.write("\n")
    with (out/"intervals.csv").open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print("cross-checked", summary["compared"], "independent bounds", len(rows))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    write_outputs(args.data, args.out)
