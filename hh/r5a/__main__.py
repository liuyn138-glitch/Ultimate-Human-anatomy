"""python -m hh.r5a synthetic --out build/new-study"""
import argparse
import os
from pathlib import Path
import sys

from . import Unavailable, encode, require, no_network, require_record_access


def run(argv=None):
    parser = argparse.ArgumentParser(prog="python -m hh.r5a", allow_abbrev=False)
    modes = parser.add_subparsers(dest="command", required=True)
    sim = modes.add_parser("synthetic", help="No network. No real inputs.", allow_abbrev=False)
    sim.add_argument("--workers", type=int, default=1, choices=range(1, 9))
    real = modes.add_parser("development", help="Suspended pending licence", allow_abbrev=False)
    for mode in (sim, real):
        mode.add_argument("--out", type=Path, required=True, help="Must not exist")
    real.add_argument("--reviewed-base", type=Path, help="Separate clean checkout of 17032bc, legacy audit only")
    fetch = modes.add_parser("cache-716", help="Suspended pending licence", allow_abbrev=False)
    for mode in (real, fetch):
        mode.add_argument("--cache", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.command != "synthetic":
        require_record_access()
    # Pin numerical thread counts before importing NumPy or starting workers.
    for name in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS", "BLIS_NUM_THREADS"):
        os.environ[name] = "1"
    if args.command == "cache-716":
        from tools.r5a.source import access_files
        _, receipts = access_files(args.cache, fetch=True)
        return dict(status="VERIFIED", inputs=receipts)
    require(not args.out.exists() and not args.out.is_symlink(), "output must be a fresh path")
    sys.addaudithook(no_network)
    from tools.r5a.study import development, synthetic
    if args.command == "synthetic":
        return synthetic(args.out, args.workers)
    return development(args.out, args.cache, args.reviewed_base)


def main():
    try:
        obj = run()
    except (Unavailable, OSError, ArithmeticError, ValueError, ImportError) as exc:
        why = str(exc) if isinstance(exc, Unavailable) else type(exc).__name__
        print(encode(dict(status="INVALID", value=None, reason=why)).decode(), end="", file=sys.stderr)
        return 2
    print(encode(obj).decode(), end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
