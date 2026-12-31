"""Check actual browser downloads and synthetic readouts against independent Python arrays."""
import argparse
from functools import lru_cache
from hashlib import sha256
from pathlib import Path

import numpy as np

from hh.r5a import CFG, CHANNELS, MODELS, require, encode, strict_load
from hh.r5a.analysis import spectral_locks
from hh.r5a.score import pairing, score
from hh.r5a.synthetic import example, state_solution
from .exchange import read_csv
from .lab import DATA, OUTPUT, reviewed

LIVE = ("E", "E_all10", "E_DC", "variation", "gain", "S_T", "S_c", "S_delta")


@lru_cache(maxsize=3)
def signals(case):
    p, q, t = example(case)
    locked, errors = spectral_locks(p, q, t)
    require(not errors and set(locked) == set(CHANNELS), "synthetic lock")
    for obj in locked.values():
        obj.verify()
    return p, q, t, locked


def shifted(case, method, delay):
    p, q, t, locks = signals(case)
    n = len(p)//2
    permutation, angles, blocks = pairing(n)
    indices = {"paired": np.arange(n), "shuffle": permutation,
               "phase": np.arange(n), "block": blocks[0]}[method]
    dt = np.full(n, delay/1000.)
    if method == "phase":
        dt -= angles*t/(2.*np.pi)
    rotation = np.exp(-2j*np.pi*np.outer(dt, np.arange(11))/t)
    return {c: data[n:][indices]*rotation for c, data in q.items()}, indices


def live(case, method, delay):
    a = signals(case)[-1]
    targets, _ = shifted(case, method, delay)
    result = {}
    for ch in CHANNELS:
        f = a[ch]
        for model in MODELS:
            v = score(f.predictions[model], targets[ch], f.model.template, f.model.mask)["values"]
            for metric in LIVE:
                result[ch, model, metric] = v[metric]
    for model in MODELS:
        for metric in LIVE:
            result["equal", model, metric] = .5*sum(result[c, model, metric] for c in CHANNELS)
    return result


def reading(row):
    case = row["scenario"]
    p, _, t, a = signals(case)
    targets, idx = shifted(case, row["method"], row["delay"])
    i = row["beat"]-len(p)//2-1
    time = row["t"]
    require("#"+str(idx[i]+len(p)//2+1)+" " in row["anchor"], "wrong target beat label")

    def reconstruct(z):
        bins = z.copy()
        bins[1:] /= 2.
        return float(np.fft.irfft(bins, n=round(t*1000), norm="forward")[time])

    expected = [reconstruct(p[row["beat"]-1])]
    for ch in CHANNELS:
        f = a[ch]
        expected += [reconstruct(z) for z in
                     (targets[ch][i], f.predictions[row["model"]][i], f.model.template)]
    err = np.abs(np.asarray(expected)-row["values"])
    require(len(row["values"]) == 7 and err[0] <= .0500001 and max(err[1:]) <= .0005001,
            "different rounded waveform")
    return float(err[0]), float(max(err[1:]))


def phase_values(data, level):
    """Recompute the UI medians from the per-seed output, independent of the summary."""
    expected, labels = {}, []
    for condition in ("clock_only", "input_change"):
        rows = [r for r in data["trials"] if r["noise_fraction"] == level and r["condition"] == condition]
        require(len(rows) == 8 and all(r["status"] == "OK" for r in rows), "phase sample")

        def med(fn):
            vals = [fn(r) for r in rows]
            return None if all(v is None for v in vals) else float(np.median(vals))

        out = dict(scored=len(rows), joint=sum(r["joint"] for r in rows),
                   D=med(lambda r: r["direction"]["D"]))
        for key, model in (("E_RCR", "RCR"), ("E_phase", "phase_reference"),
                           ("E_base", "template"), ("E_free", "free")):
            out[key] = med(lambda r: r["scores"][model]["E"])
        for key in ("S_c", "aligned_S_c", "S_delta"):
            out[key] = med(lambda r: r["scores"]["RCR"][key])
        for k in ("S_c", "aligned_S_c"):
            v = out[k]
            labels.append("不可评估" if v is None else "≈ 0" if abs(v) < 1.e-12 else f"{v:.3f}")
        for k, v in out.items():
            expected[("phase_"+condition, f"median_noise_{level:g}", "equal", "phase_comparison", k)] = v
    return expected, labels


def run(folder, html=OUTPUT):
    r = strict_load((folder/"browser.json").read_bytes())
    require(r["html_sha256"] == sha256(html.read_bytes()).hexdigest(), "wrong page")
    require(not r["external"] and not r["errors"] and r["offline"] and
            set(r["models"]) == set(MODELS) and len(r["factors"]) == 6 and len(r["geometry"]) == 25,
            "browser smoke or coverage")
    require(all(not x["clipped"] and not x["overlaps"] and x["width"] == x["viewport"]
                for x in r["geometry"]), "geometry")
    for shot in r["screens"]:
        require(sha256((folder/(shot["name"]+".png")).read_bytes()).hexdigest() == shot["sha256"],
                "wrong screenshot")
    # Values on the historical tab may only be looked up in the frozen public table.
    archive = reviewed("development-metrics", "development")
    synth = strict_load((DATA/"synthetic-metrics.json").read_bytes())
    def key(row):
        return tuple(row[k] for k in ("subject", "split", "channel", "model", "metric"))

    frozen = {key(x): x for x in archive+synth}
    diffs, comparable = [], []
    phase = reviewed("phase-control", "synthetic")
    phase_levels = set()
    n_export = n_historical = n_live = n_phase = 0
    methods = set()
    recorded = set()
    for export in r["files"]:
        raw = (folder/export["file"]).read_bytes()
        require(sha256(raw).hexdigest() == export["sha256"], "bad export bytes")
        rows = read_csv(raw)
        n_export += len(rows)
        view = export["page"]
        if view == "lab":
            case, method, delay = (export[k] for k in ("scenario", "method", "delay"))
            methods.add((case, method))
            expected = live(case, method, delay)
            require(len(rows) == len(expected)+3, "live coverage")
            for row in rows:
                require(row["subject"] == case and row["split"] == f"{method}_delay_{delay}ms",
                        "wrong CSV context")
                if row["channel"] == "system":
                    if row["metric"] == "test_delay":
                        require(row["value"] == delay and row["unit"] == "ms", "wrong delay")
                    continue
                val = expected.pop((row["channel"], row["model"], row["metric"]))
                diffs.append(abs(val-row["value"]))
                comparable.append(diffs[-1]/max(1., abs(val)))
                n_live += 1
            require(not expected, "omitted live metric")
        else:
            solution, instrument = {}, {}
            phase_rows = {}
            if view == "contrast":
                phase_rows, labels = phase_values(phase, export["noise"])
                require(labels == export["skills"], "wrong phase bars")
                phase_levels.add(export["noise"])
            for row in rows:
                if row["subject"].startswith("phase_"):
                    value = phase_rows.pop(key(row))
                    require(value == row["value"] and row["source_kind"] == "synthetic" and
                            row["unit"] == "1" and row["status"] == ("OK" if value is not None else "UNAVAILABLE"),
                            "phase export")
                    n_phase += 1
                    continue
                if row["subject"] == "instrument":
                    instrument[row["metric"]] = row["value"]
                    continue
                if row["subject"] == "one_tone":
                    solution[row["metric"]] = row["value"]
                    continue
                want = frozen[key(row)]
                require(row["status"] == want["status"] and row["value"] == want["value"] and
                        row["unit"] == want["unit"], "wrong frozen readout")
            if view == "record":
                require(all(x["source_kind"] == "development" for x in rows), "mixed source")
                n_historical += len(rows)
                recorded.add(export["split"])
            if view == "contrast":
                require(not phase_rows, "incomplete phase metrics")
                wideband = reviewed("ambiguity", "synthetic")
                same = next(r for r in wideband["lowpass"] if r["frequency_hz"] == export["fc"])
                require(all(abs(instrument[k]-same[k]) < 1.e-12 for k in ("Rp", "Rd", "C", "L", "frequency_hz"))
                        and instrument["relative_max"] < 1.e-12, "different wideband solution")
                require(solution["Rp"] == export["rp"], "tone slider")
                p, _, t, _ = signals("high")
                base = CFG["synthetic"]["truth"][0]
                periods = np.full(len(p), t)
                a = state_solution(p, periods, base["rp"], base["rd"], base["c"])
                b = state_solution(p, periods, solution["Rp"], solution["Rd"], solution["C"],
                                   delay_s=solution["delay_ms"]*.001)
                delta = np.linalg.norm(a-b, axis=0)/np.linalg.norm(a, axis=0)
                require(max(abs(solution["E"]-delta[1]), abs(solution["E_second_tone"]-delta[2]),
                            delta[1]) < 1.e-12, "different analytic solution")
    require(methods == {(s, m) for s in ("high", "low", "independent") for m in
                        ("paired", "shuffle", "phase", "block")} and
            recorded == {"archive", "pressure"} and len(r["files"]) == 22, "missing exports")
    require(max(comparable) < 1.e-10, "compiled metrics differ")
    require(phase_levels == {0, .02, .1, .3} and n_phase == 100, "phase controls not covered")
    require(len(r["wave_samples"]) == 12, "missing displayed samples")
    errors = np.array([reading(row) for row in r["wave_samples"]])
    return dict(schema="healthhub.r5a.browser_check.v1", browser=r["browser"], page=r["html_sha256"],
                downloads=len(r["files"]), records=n_export, historical_table_lookups=n_historical,
                live_metrics=n_live, phase_metrics=n_phase, max_abs_difference=max(diffs),
                max_scaled_difference=max(comparable),
                formula="abs(browser-python)/max(1,abs(python))", waveform_readouts=int(errors.shape[0]*7),
                max_rounding_pressure_mmHg=float(errors[:, 0].max()),
                max_rounding_flow_ml_s=float(errors[:, 1].max()), status="OK")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("folder", type=Path)
    ap.add_argument("--html", type=Path, default=OUTPUT)
    args = ap.parse_args()
    record = run(args.folder, args.html)
    with (args.folder/"check.json").open("xb") as f:
        f.write(encode(record))
    print(encode(record).decode(), end="")
