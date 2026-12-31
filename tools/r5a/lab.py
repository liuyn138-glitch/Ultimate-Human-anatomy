"""Build a self-contained page from a reviewed set of inputs. Standard library only."""
import argparse
from base64 import b64encode
from hashlib import sha256
from pathlib import Path

from hh.r5a import CFG, CHANNELS, CONFIG_HASH, PLAN, ROOT, encode, require, strict_load
from .exchange import COLUMNS

FOLDER = Path(__file__).resolve().parent
DATA = ROOT/"reports/codex/r5a/data"
OUTPUT = ROOT/"examples/r5a/HealthHub-Renal-Prediction.html"
APPROVED = {
    "phase-control": "92f9be2220a07730079c86ee7ac133f3f454c4400f0a11fba167460baa13484e",
    "ambiguity": "a7dc471667b57315e71bb93bb7b0386a1f8bc023b9dc2fa70d31817aabd68d58",
    "fixtures": "8bbcd8a02aea9afdfdcd2b45c97f7871b47311b8b36d9134f233ac0acfc7855b",
    "development-metrics": "6f9bf470c69208d359bc39855c043186d4ce24200f19d45959d68c20194bd9c3",
    "synthetic": "71d6b52b43cbffb26cbec28d8369accf2f15d8381c743d9b095417623f7dec27",
    "development": "03df8dafa9f3bd0be6f1f4069fc073edb08e2c7ad17b5b3ee184355db11b659b",
    "supplement": "83039bd2f45a2ecd695ba1626f47f3b3c3e1e3eab742f5772f74d6c77a17e095",
}


def reviewed(name, kind, *, synthetic_dir=DATA):
    # A replay may supply its own synthetic files. Frozen aggregate paths never change.
    require(name in APPROVED, "unknown page input")
    source = synthetic_dir if kind == "synthetic" else DATA
    path = source/(name+".json")
    require(not path.is_symlink() and path.is_file(), "missing or linked page input: "+name)
    data = path.read_bytes()
    require(sha256(data).hexdigest() == APPROVED[name], "review new data first")
    obj = strict_load(data)
    if name == "development-metrics":
        require(all(r["source_kind"] == kind and r["config_sha256"] == CONFIG_HASH and
                    r["subject"] == "716" for r in obj), "mixed sources")
        return obj
    require(obj["source_kind"] == kind, "mixed sources")
    if name != "supplement":
        require(obj["config_sha256"] == CONFIG_HASH, "unknown configuration")
    return obj


def payload(*, synthetic_dir=DATA):
    # Whitelist scalars for 716. No time series, Fourier coefficients or animal model parameters.
    dev, post = reviewed("development", "development"), reviewed("supplement", "development")
    pre_pause = reviewed("development-metrics", "development")
    summary = {}
    for key in ("archive", "pressure"):
        src = dev["splits"][key]
        extra = post["splits"][key]["channels"]
        columns = {}
        for ch in CHANNELS:
            detail = src["channels"][ch]
            row = extra[ch]
            columns[ch] = dict(scores={m: v["values"] for m, v in detail["scores"].items()},
                               harmonics=detail["training"]["harmonics"],
                               training_energy=detail["training"]["kept_q_fraction"],
                               block_q95=detail["scores"]["RCR"]["controls"]["blocks"]["S_c"]["q95"],
                               anchored={m: score["E"] for m, score in row["beats"].items()},
                               fixed={m: score["within"] for m, score in row["fixed_windows"]["models"].items()})
        post_E = {r["model"]: r["value"] for r in pre_pause if r["split"] == key+".post.beats" and
                  r["channel"] == "equal" and r["metric"] == "E"}
        summary[key] = dict(channels=columns, equal=src["equal"], split=src["partition"], anchored=post_E,
                            interval=src["paired_resampling"]["durations_beats"]["30"])
    synth = reviewed("synthetic", "synthetic", synthetic_dir=synthetic_dir)
    wideband = reviewed("ambiguity", "synthetic", synthetic_dir=synthetic_dir)
    data = reviewed("fixtures", "synthetic", synthetic_dir=synthetic_dir)
    phase = reviewed("phase-control", "synthetic", synthetic_dir=synthetic_dir)
    return dict(sha=CONFIG_HASH, plan=PLAN, columns=COLUMNS, channels=CHANNELS, models=CFG["models"],
                weak=CFG["assessment"]["beat_signal_floor"], eps=CFG["mask"]["relative_norm_floor"],
                cases=data["cases"], pair=data["pairing"], row=synth["row_fixture"]["errors"],
                truth=CFG["synthetic"]["truth"], one_tone=synth["one_tone"]["examples"],
                wideband=wideband["lowpass"], transfer_points=wideband["transfer_points"],
                state=synth["state"], clock=synth["common_clock"]["rows"], sweep=synth["sweep"],
                noise={ch: synth["phase_only"][ch]["rotate_template"]["S_c"] for ch in CHANNELS},
                failures={k: {key: row[key] for key in ("value", "reason", "status")}
                          for k, row in synth["failures"].items()},
                phase_control=phase["summary"], development=summary)


def render(*, synthetic_dir=DATA):
    template, css = [(FOLDER/f).read_text(encoding="utf8") for f in ("lab.html", "lab.css")]
    js = "\n".join((FOLDER/f).read_text(encoding="utf8")
                   for f in ("math.js", "charts.js", "tables.js", "instrument.js", "phase.js",
                             "summary.js", "lab.js"))
    data = encode(payload(synthetic_dir=synthetic_dir)).decode().replace("<", "\\u003c")
    require("</script" not in js.lower() and "</style" not in css.lower(), "unsafe resource")
    code_hash = b64encode(sha256(js.encode()).digest()).decode()
    for name, body in (("HASH", code_hash), ("CSS", css), ("JS", js), ("DATA", data)):
        token = "<!--R5A_"+name+"-->"
        require(template.count(token) == 1, "template token "+token)
        template = template.replace(token, body)
    return template.encode()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, help="Write a new HTML file. Defaults to verify-only.")
    args = parser.parse_args()
    content = render()
    if args.out:
        with args.out.open("xb") as stream:
            stream.write(content)
    else:
        require(OUTPUT.read_bytes() == content, "different bundled page")
    print(sha256(content).hexdigest(), len(content))


if __name__ == "__main__":
    main()
