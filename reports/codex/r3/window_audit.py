"""Independent decimal check of Table IV and VI windows. See docs/r3/WINDOWS.md."""
import argparse
from collections import Counter
from decimal import Decimal as D, localcontext
from fractions import Fraction as F
from hashlib import sha256
import csv
import io
import json
from pathlib import Path
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
EX = HERE.parents[2]/"examples/r3"
KEYS = ("p", "q", "dr", "dp")
METRICS = ("RMS", "MAX", "SYS", "DIAS")
RESIDUALS = (("p", "SYS"), ("q", "DIAS"), ("dr", "DIAS"), ("dp", "MAX"))


def check(test, message):
    if not test:
        raise ValueError(message)


def read(path):
    return json.loads(path.read_bytes(), parse_float=D)


def save(out, rows):
    with out.open("x", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=rows[0].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def parse(raw):
    records = [tuple(map(D, row.split())) for row in raw.decode("ascii").splitlines() if row.strip()]
    check(records and all(len(r) == 5 and all(v.is_finite() for v in r) for r in records), "numeric input")
    start = int(1000*records[0][0])
    check(start in (0, 1) and all(abs(1000*r[0]-start-i) < D("1e-6")
                                for i, r in enumerate(records)), "time grid")
    return start, tuple(zip(*(r[1:] for r in records)))


def load(folder, item, names):
    raw = (folder/item["name"]).read_bytes()
    check(len(raw) == item["bytes"] and sha256(raw).hexdigest() == item["sha256"], "input digest")
    result = {}
    with ZipFile(io.BytesIO(raw)) as z:
        for path, checksum in item["members"].items():
            if "/NumData/" not in path:
                continue
            b = z.read(path)
            name = Path(path).stem
            check(sha256(b).hexdigest() == checksum and name not in result, "member digest")
            result[name] = parse(b)
    check(set(result) == set(names) | {"3D"}, "schemes")
    return result


def window(samples, n, base, offset, by_row, cyclic):
    """Return the original millisecond of the first sample and the selected columns."""
    first, columns = samples
    check(0 <= offset < n and n > 0 and len(set(map(len, columns))) == 1, "index")
    i = base - (0 if by_row else first)
    if i < 0 or i+n+(0 if cyclic else offset) > len(columns[0]):
        return None
    if cyclic:
        chosen = tuple(c[i+offset:i+n]+c[i:i+offset] for c in columns)
    else:
        chosen = tuple(c[i+offset:i+offset+n] for c in columns)
    return first+i+offset, chosen


def measures(cols, truth):
    """Paper quantities in percent. No correction for any DC difference."""
    result = {}
    for k, x, y in zip(KEYS, cols, truth, strict=True):
        check(max(y) > 0 and (k != "p" or min(y) > 0), "normalization")
        peak = max(y)
        dif = [(a-b)/(b if k == "p" else peak) for a, b in zip(x, y, strict=True)]
        result[k] = dict(RMS=100*(sum(v*v for v in dif)/len(dif)).sqrt(),
                         MAX=100*max(map(abs, dif)),
                         SYS=100*(max(x)-peak)/peak,
                         DIAS=100*(min(x)-min(y))/(min(y) if k == "p" else peak))
    return result


def bounds(v):
    """Closed interval assuming nearest rounding at the last *printed* digit."""
    half = F(10)**v.as_tuple().exponent/2
    return F(v)-half, F(v)+half


def extrema(v, op):
    return tuple(map(op, zip(*v)))


def subtract(a, b):
    return a[0]-b[1], a[1]-b[0]


def absolute(a):
    lo, hi = a
    return (0 if lo <= 0 <= hi else min(abs(lo), abs(hi))), max(abs(lo), abs(hi))


def interval(x, y, metric):
    """Conservative enclosure for the predeclared non-RMS quantities, with positive max(y)."""
    x, y = list(map(bounds, x)), list(map(bounds, y))
    den = extrema(y, max)
    check(den[0] > 0, "nonpositive denominator")
    if metric in ("SYS", "DIAS"):
        op = min if metric == "DIAS" else max
        num = subtract(extrema(x, op), extrema(y, op))
    elif metric == "MAX":
        num = extrema([absolute(subtract(a, b)) for a, b in zip(x, y, strict=True)], max)
    else:
        raise ValueError(metric)
    # p,DIAS and p,MAX are outside the four target cases and use different denominators.
    quotients = [100*u/v for u in num for v in den]
    return min(quotients), max(quotients)


def exact_bound(entry, x, y):
    metric, k = entry["metric"], entry["quantity"]
    check((k, metric) in RESIDUALS, "unregistered interval")
    a, b = interval(x, y, metric)
    p = F(entry["printed_pct"])
    gap = max(F(0), p-F(1, 200)-b, a-p-F(1, 200))
    def decimal(f):
        return str(D(f.numerator)/D(f.denominator))
    return dict(quantity=k, metric=metric, printed_pct=str(entry["printed_pct"]),
                nominal_pct=str(entry["computed_pct"]), lower_fraction=str(a), upper_fraction=str(b),
                lower_pct=decimal(a), upper_pct=decimal(b),
                minimum_gap_pp=decimal(gap), separated=gap > 0)


def original_rows():
    with (HERE/"results/printed.csv").open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    data = {(r["benchmark"], r["method"], int(r["offset_ms"]), r["scheme"], r["quantity"], r["metric"]): r
            for r in rows}
    check(len(data) == len(rows) == 1152, "prior analysis")
    return data


def inspect_benchmark(folder, spec, item, name, previous, target):
    info, expected = spec[name], spec["paper"][name]["values_pct"]
    n, base = info["n"], info["base_ms"]
    archive = load(folder, item, expected)
    zero, truth = archive.pop("3D")
    check(zero == 0 and len(truth[0]) == n, "reference cycle")
    for method in ("timestamp", "row"):
        by_row = method == "row"
        for code, samples in archive.items():
            windows = [window(samples, n, base-i*n, 0, by_row, False) for i in (0, 1)]
            check(all(windows), "missing nominal cycle")
            (at, xs), (before, ys) = windows
            for key, xx, yy in zip(KEYS, xs, ys, strict=True):
                target["changes"].append(dict(benchmark=name, method=method, scheme=code,
                    nominal_first_ms=at, prior_first_ms=before, quantity=key,
                    max_abs_change=max(abs(a-b) for a, b in zip(xx, yy, strict=True))))
            for generation in (0, 1):
                plain = measures(windows[generation][1], truth)
                for offset in info["origins_ms"]:
                    for mode in ("contiguous", "circular"):
                        circ = mode == "circular"
                        result = window(samples, n, base-generation*n, offset, by_row, circ)
                        tag = dict(benchmark=name, method=method, scheme=code, cycles_back=generation,
                                   offset_ms=offset, mode=mode)
                        if result is None:
                            target["missing"].append(tag)
                            continue
                        begin, cols = result
                        values = measures(cols, truth)
                        if circ:
                            for key in KEYS:
                                for measure in ("SYS", "DIAS"):
                                    check(values[key][measure] == plain[key][measure], "lost cyclic invariant")
                                    target["invariants"] += 1
                        for j, key in enumerate(KEYS):
                            for metric in METRICS:
                                computed = values[key][metric]
                                printed = expected[code][key][metric]
                                diff = computed-printed
                                row = dict(**tag, first_ms=begin, quantity=key, metric=metric,
                                           printed_pct=printed, computed_pct=computed, delta_pp=diff)
                                target["values"].append(row)
                                if not circ:
                                    pk = (name, method, offset, code, key, metric)
                                    if pk in previous and begin == int(previous[pk]["first_ms"]):
                                        prior = previous.pop(pk)
                                        err = abs(computed-D(prior["computed_pct"]))
                                        check(err <= D("1e-9") and printed == D(prior["printed_pct"])
                                              and int(prior["last_ms"]) == begin+n-1, "prior result differs")
                                        target["checked"].append(err)
                                if (name, method, code, generation, offset, mode) == (
                                        "carotid", "row", "FVM", 0, 56, "contiguous") and (key, metric) in RESIDUALS:
                                    target["bounds"].append(exact_bound(row, cols[j], truth[j]))


def aggregate(rows):
    keys = ("benchmark", "method", "cycles_back", "offset_ms", "mode")
    groups = {}
    for row in rows:
        groups.setdefault(tuple(row[k] for k in keys), []).append(row)
    for tag, group in sorted(groups.items()):
        keep = Counter(r["metric"] for r in group if abs(r["delta_pp"]) <= D(".005"))
        yield dict(zip(keys, tag), schemes=len(group)//16, compared=len(group), within_half_digit=keep.total(),
                   within_PR20=sum(abs(r["delta_pp"]) <= D(".012") for r in group),
                   **{m: keep[m] for m in METRICS}, mean_abs_pp=sum(abs(r["delta_pp"]) for r in group)/len(group),
                   max_abs_pp=max(abs(r["delta_pp"]) for r in group))


def run(folder, out):
    spec = read(EX/"origins.json")
    item, = [k for k in read(EX/"inputs.json")["files"] if k["name"].startswith("Benchmark2")]
    inputs = {"carotid": item, "aorta": spec["secondary_input"]}
    target = dict(invariants=0, checked=[], bounds=[], changes=[], values=[], missing=[])
    previous = original_rows()
    with localcontext() as ctx:
        ctx.prec = 52
        for name, item in inputs.items():
            inspect_benchmark(folder, spec, item, name, previous, target)
        check(not previous and len(target["bounds"]) == 4, "incomplete comparison")
        groups = list(aggregate(target["values"]))
        check(len(target["values"]) + 16*len(target["missing"]) == 4608, "missing metrics")
        report = dict(exploratory=True, digits=ctx.prec, units=dict(p="kPa", q="mL/s", dr="mm", dp="kPa"),
                      sources={k: v["sha256"] for k, v in inputs.items()},
                      checked=len(target["checked"]), maximum_reference_difference_pp=str(max(target["checked"])),
                      unchanged_extrema=target["invariants"], missing=target["missing"], bounds=target["bounds"],
                      metrics=len(target["values"]), hypothesis="nearest rounding at final archived decimal only")
        out.mkdir(parents=True)
        save(out/"slices.csv", groups)
        save(out/"values.csv", target["values"])
        save(out/"change.csv", target["changes"])
        with (out/"audit.json").open("x", encoding="utf-8", newline="\n") as f:
            json.dump(report, f, indent=2, sort_keys=True, allow_nan=False)
            f.write("\n")
        print("checked", report["checked"], "intervals", len(target["bounds"]),
              "invariants", target["invariants"], "unavailable slices", len(target["missing"]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("data", "out"):
        parser.add_argument("--"+name, required=True, type=Path)
    args = parser.parse_args()
    run(args.data, args.out)
