"""Run a reproducible single-vessel experiment, separate from healthhub.py."""
import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import hashlib
from pathlib import Path
import platform
import time

from .physics import CONFIG, protocol


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def simulate(args):
    from .cases import matrix, record, write
    from .boileau import acquire, MANIFEST
    if not 1 <= args.workers <= 16:
        raise ValueError("workers must be between 1 and 16")
    cfg = protocol()
    jobs = matrix(cfg)
    if args.only:
        jobs = [j for j in jobs if j[0] in args.only]
        if set(args.only) != {j[0] for j in jobs}:
            raise ValueError("unknown case name")
    args.out.mkdir(parents=True)
    tic = time.perf_counter()
    blocked = []
    if any(j[0].startswith(("A-", "B")) for j in jobs):
        try:
            acquire(args.data, download=args.fetch)
        except (ValueError, OSError) as exc:
            print("BLOCKED external tables", type(exc).__name__, flush=True)
            blocked = ["Boileau A table comparison", "Boileau B"]
            jobs = [j for j in jobs if not j[0].startswith("B")]
    inputs = dict(configuration=digest(CONFIG), manifest=digest(MANIFEST), python=platform.python_version(),
                  modules={f.name: digest(f) for f in sorted(CONFIG.parents[2].joinpath("hh/pulse").glob("*.py"))},
                  jobs=jobs, workers=args.workers, blocked=blocked)
    write(args.out/"inputs.json", inputs)
    rows = {}
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        handles = [pool.submit(record, j, args.data, args.out) for j in jobs]
        for done in as_completed(handles):
            key, status, elapsed, error = done.result()
            rows[key] = status
            print(key, status, round(elapsed, 3), error or "", flush=True)
    write(args.out/"run.json", dict(status=rows, blocked=blocked, elapsed_s=time.perf_counter()-tic))
    return 1 if blocked or any(v != "computed" for v in rows.values()) else 0


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(required=True)
    solver = sub.add_parser("solve", help="Compute the preregistered waves and per-step SI fluxes")
    solver.add_argument("--data", type=Path, default=Path("build/inputs"))
    solver.add_argument("--out", type=Path, required=True)
    solver.add_argument("--workers", type=int, default=4)
    solver.add_argument("--only", nargs="+", help="Optional subset, e.g. B C-match")
    solver.add_argument("--fetch", action="store_true", help="Get missing pinned Boileau tables from Figshare")
    solver.set_defaults(func=simulate)
    args = p.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
