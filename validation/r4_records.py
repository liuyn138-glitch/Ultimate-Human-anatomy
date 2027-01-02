"""Strict copies of the R4 records and the effect of the endpoint convention.

    python validation/r4_records.py                # check the copies and print the comparison
    python validation/r4_records.py --write        # write both copies and results/r4_endpoints.json

The historical files hold the token NaN, which is not JSON: a strict reader such as
JSON.parse refuses them. They stay as they are. Each copy holds null instead, plus the
place and the reason of every replaced value. Only committed summaries are read.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from pathlib import Path

RESULTS = Path(__file__).resolve().parent.parent / "reports/claude/results"
SOURCES = {"r4": 2, "r4_courses": 17}     # file and number of nonfinite values found in the audit
MU, RHO = 4e-3, 1060.0                    # Pa s and kg/m^3, as in R4
MMHG, ML = 133.322387415, 1e-6            # Pa and m^3
REASONS = {"rays": "no direction showed an edge at half height, so there is no radius (share is 0)",
           "threshold": "the centre of the section is darker than the threshold, so there is no connected area",
           "bias_mm": "the threshold method found no lumen in any repetition, so there is nothing to average",
           "sd_mm": "the threshold method found no lumen in any repetition, so there is nothing to average"}


def nonfinite(x: object, path: tuple = ()):
    if isinstance(x, dict):
        for k, v in x.items():
            yield from nonfinite(v, (*path, k))
    elif isinstance(x, list):
        for i, v in enumerate(x):
            yield from nonfinite(v, (*path, i))
    elif isinstance(x, float) and not math.isfinite(x):
        yield path, x


def pointer(path: tuple) -> str:
    """RFC 6901."""
    return "".join("/" + str(p).replace("~", "~0").replace("/", "~1") for p in path)


def strict(name: str) -> dict:
    raw = (RESULTS / f"{name}.json").read_bytes()
    data = json.loads(raw)
    replaced = []
    for path, value in list(nonfinite(data)):
        target = data
        for p in path[:-1]:
            target = target[p]
        field = next(p for p in reversed(path) if isinstance(p, str))
        target[path[-1]] = None
        replaced.append({"path": pointer(path), "was": {True: "NaN", False: "Infinity" if value > 0 else "-Infinity"}[math.isnan(value)], "value": None, "reason": REASONS[field]})
    if len(replaced) != SOURCES[name]:
        raise ValueError(f"{name}: {len(replaced)} nonfinite values, {SOURCES[name]} expected")
    return {"schema": "healthhub.claude.strict-copy.v1", "version": "1.0.0", "source": {"file": f"reports/claude/results/{name}.json", "sha256": hashlib.sha256(raw.replace(b"\r\n", b"\n")).hexdigest()},
            "replaced": replaced, "human_review": "pending", "data": data}


def text(x: dict) -> str:
    return json.dumps(x, ensure_ascii=False, allow_nan=False, separators=(",", ":")).replace('"data":', '\n"data":', 1).replace('"replaced":', '\n"replaced":', 1) + "\n"


# --------------------------------------------------------------------------
# N bins or N - 1 intervals
# --------------------------------------------------------------------------

def line_integrals(s: list[float], r: list[float]) -> dict:
    """Resistance and inertance in mmHg s/mL and mmHg s^2/mL for both conventions; s and r in mm.

    bins: every section stands for 1 mm, so N sections cover N mm, half a millimetre beyond
    the first and the last centre. trapezoid: from the first to the last centre, N - 1 mm.
    With sections 1 mm apart the difference is exactly half of the two end bins.
    """
    unit = MMHG / ML
    laws = {"resistance": [8 * MU / (math.pi * (1e-3 * x) ** 4) / unit for x in r], "inertance": [RHO / (math.pi * (1e-3 * x) ** 2) / unit for x in r]}
    out = {}
    for name, f in laws.items():
        out[name] = {"bins": 1e-3 * len(f) * math.fsum(f) / len(f), "trapezoid": 1e-3 * math.fsum((b - a) * (x + y) / 2 for a, b, x, y in zip(s, s[1:], f, f[1:])), "half_end_bins": 0.5e-3 * (f[0] + f[-1])}
        out[name]["change_percent"] = 100 * (out[name]["trapezoid"] / out[name]["bins"] - 1)
    return out


def endpoints() -> dict:
    """Both conventions for the free main stem of every vessel, from the committed sections."""
    courses = json.loads((RESULTS / "r4_courses.json").read_bytes())
    published = {(v["case"], v["vessel"]): v for e in json.loads((RESULTS / "r4.json").read_bytes())["experiments"] if e["id"] == "R4-8" for v in e["vessels"]}
    rows = []
    for c in courses:
        for v in c["vessels"]:
            main = v["main"]
            part = main["rows"][main["first"]:main["last"]]
            ok = [x for x in part if x["ok"]]
            made = line_integrals([x["s"] for x in ok], [x["fit"] for x in ok])
            whole = len(part) / len(ok)               # R4 spreads the mean over rejected sections too
            old = published[c["case"], v["vessel"]]
            rows.append({"case": c["case"], "vessel": v["vessel"], "sections": len(part), "accepted": len(ok), "covered_mm": {"bins": float(len(part)), "trapezoid": ok[-1]["s"] - ok[0]["s"]},
                         "difference_from_published": {"resistance": whole * made["resistance"]["bins"] / old["resistance_mmHg_s_ml"] - 1, "inertance": whole * made["inertance"]["bins"] / old["inertance_mmHg_s2_ml"] - 1}, **made})
    def span(f) -> dict:
        x = sorted(map(f, rows))
        return {"smallest": x[0], "median": (x[(len(x) - 1) // 2] + x[len(x) // 2]) / 2, "largest": x[-1]}
    return {"schema": "healthhub.claude.r4-endpoints.v1", "viscosity_pa_s": MU, "density_kg_m3": RHO, "vessels": rows, "human_review": "pending: side, endpoints and connection",
            "change_percent": {k: span(lambda r: r[k]["change_percent"]) for k in ("resistance", "inertance")}}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args(argv)
    made = {f"{n}_strict.json": text(strict(n)) for n in SOURCES}
    table = endpoints()
    made["r4_endpoints.json"] = json.dumps(table, indent=1, allow_nan=False) + "\n"
    wrong = []
    for name, content in made.items():
        if args.write:
            (RESULTS / name).write_text(content, encoding="utf-8", newline="\n")
        elif not (RESULTS / name).is_file() or (RESULTS / name).read_text(encoding="utf-8") != content:
            wrong.append(name)
    for k, v in table["change_percent"].items():
        print(f"{k}: trapezoid against bins {v['median']:+.2f} % (median), {v['smallest']:+.2f} to {v['largest']:+.2f} %")
    print("copies differ: " + ", ".join(wrong) if wrong else "strict copies match the historical files")
    return int(bool(wrong))


if __name__ == "__main__":
    sys.exit(main())
