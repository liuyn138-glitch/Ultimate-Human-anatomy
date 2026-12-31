"""One-command offline study, analytical supplement and page. No archive file interface."""
import argparse
from hashlib import sha256
import os
from pathlib import Path
import sys

from hh.r5a import CONFIG_HASH, encode, no_network, require, strict_load
from .lab import DATA, OUTPUT, render

PRIMARY = {"synthetic.json", "fixtures.json", "sweep.json", "synthetic-index.json",
           "synthetic-metrics.json", "synthetic-metrics.csv"}
ADDITIONAL = {"ambiguity.json", "ambiguity-metrics.csv", "ambiguity-metrics.json"}


def receipt(results, page):
    require(set(f.name for f in results.iterdir()) == PRIMARY | ADDITIONAL, "incomplete coverage")
    matched, changed = {}, {}
    for name in sorted(PRIMARY | ADDITIONAL | {OUTPUT.name}):
        produced, reference = ((page, OUTPUT) if name == OUTPUT.name else (results/name, DATA/name))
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
    from .study import synthetic
    out.mkdir(parents=True)
    results = out/"results"
    info = synthetic(results, workers)
    for name, raw in outputs(study()).items():
        with (results/name).open("xb") as fp:
            fp.write(raw)
    with (out/OUTPUT.name).open("xb") as fp:
        fp.write(render())
    note = receipt(results, out/OUTPUT.name)
    note.update(workers=workers, base_rows=info["metrics"],
                supplement_rows=len(strict_load((results/"ambiguity-metrics.json").read_bytes())))
    with (out/"receipt.json").open("xb") as fp:
        fp.write(encode(note))
    return note


if __name__ == "__main__":
    ap = argparse.ArgumentParser(allow_abbrev=False)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=4, choices=range(1, 9))
    args = ap.parse_args()
    checked = execute(args.out, args.workers)
    print("identical", len(checked["identical"]), "changed", sorted(checked["mismatched"]))
    sys.exit(0 if checked["complete"] else 1)
