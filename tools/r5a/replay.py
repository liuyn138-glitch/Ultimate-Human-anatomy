"""One-command offline study, analytical supplement and page. No archive file interface."""
import argparse
from hashlib import sha256
import os
from pathlib import Path
import sys

from hh.r5a import CONFIG_HASH, Unavailable, encode, no_network, require, strict_load
from .lab import DATA, OUTPUT, render

PRIMARY = {"synthetic.json", "fixtures.json", "sweep.json", "synthetic-index.json",
           "synthetic-metrics.json", "synthetic-metrics.csv"}
ADDITIONAL = {name+suffix for name in ("ambiguity", "phase-control")
              for suffix in (".json", "-metrics.csv", "-metrics.json")}


def receipt(results, page, *, blocked=None):
    files = list(results.iterdir())
    require({f.name for f in files} == PRIMARY | ADDITIONAL and
            all(not f.is_symlink() and f.is_file() for f in files), "incomplete coverage")
    matched, changed = {}, {}
    for name in sorted(PRIMARY | ADDITIONAL | {OUTPUT.name}):
        produced, reference = ((page, OUTPUT) if name == OUTPUT.name else (results/name, DATA/name))
        if name == OUTPUT.name and blocked:
            changed[name] = dict(want=sha256(reference.read_bytes()).hexdigest(), got=None,
                                 reason=blocked)
            continue
        got = sha256(produced.read_bytes()).hexdigest()
        want = sha256(reference.read_bytes()).hexdigest()
        if got == want:
            matched[name] = got
        else:
            changed[name] = dict(want=want, got=got)
    return dict(schema="healthhub.r5a.exact.v1", config_sha256=CONFIG_HASH, identical=matched,
                mismatched=changed, complete=not changed, external_record_read=False)


def execute(out, workers):
    require(not out.exists() and not out.is_symlink(), "choose a fresh output")
    for key in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS", "BLIS_NUM_THREADS"):
        os.environ[key] = "1"
    sys.addaudithook(no_network)
    from .ambiguity import outputs, study
    from .phase import outputs as phase_outputs
    from .study import synthetic
    out.mkdir(parents=True)
    results = out/"results"
    info = synthetic(results, workers)
    for name, raw in (outputs(study()) | phase_outputs()).items():
        with (results/name).open("xb") as fp:
            fp.write(raw)
    note = build_page(results, out/OUTPUT.name)
    note.update(workers=workers, base_rows=info["metrics"],
                phase_rows=len(strict_load((results/"phase-control-metrics.json").read_bytes())),
                supplement_rows=len(strict_load((results/"ambiguity-metrics.json").read_bytes())))
    with (out/"receipt.json").open("xb") as fp:
        fp.write(encode(note))
    return note


def build_page(results, page):
    """Require new synthetic inputs. Never substitute an old page on a failed replay."""
    try:
        raw = render(synthetic_dir=results)
    except Unavailable as exc:
        note = receipt(results, page, blocked=str(exc))
    else:
        with page.open("xb") as fp:
            fp.write(raw)
        note = receipt(results, page)
    note["page_inputs"] = {"synthetic": "this_run", "development": "frozen_aggregates"}
    return note


if __name__ == "__main__":
    ap = argparse.ArgumentParser(allow_abbrev=False)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=4, choices=range(1, 9))
    args = ap.parse_args()
    checked = execute(args.out, args.workers)
    print("identical", len(checked["identical"]), "changed", sorted(checked["mismatched"]))
    sys.exit(0 if checked["complete"] else 1)
