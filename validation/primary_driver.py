"""Black-box driver for the primary solver. Not part of the validator.

It starts the primary implementation in a separate interpreter and returns only
its outputs. Reference values never come from here: check.py, the reference
modules and conservation.py do not import this file.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

DEFAULT_ROOT = Path(__file__).resolve().parent.parent

_SIMULATE = """
import sys
from hh.renal import simulate
simulate(sys.argv[1], n=int(sys.argv[2]))
"""

_CYCLE = """
import json, sys
from hh.renal import Bed, cycle
request = json.loads(sys.stdin.read())
try:
    rows, stats = cycle(Bed(**request["bed"]), **request["options"])
    print(json.dumps({"rows": rows, "stats": stats}))
except (ValueError, ArithmeticError, TypeError) as error:
    print(json.dumps({"error": type(error).__name__, "message": str(error)}))
"""

_SPLIT = """
import json, sys
from hh.renal import split
request = json.loads(sys.stdin.read())
try:
    print(json.dumps({"flows": split(request["rl"], request["rr"], **request["options"])}))
except (ValueError, TypeError, ZeroDivisionError) as error:
    print(json.dumps({"error": type(error).__name__, "message": str(error)}))
"""


class PrimaryUnavailable(RuntimeError):
    """hh/ is absent or cannot be executed."""


def available(root: Path = DEFAULT_ROOT) -> bool:
    return (root / "hh" / "renal.py").is_file()


def _run(root: Path, code: str, arguments: list[str], stdin: str = "") -> str:
    if not available(root):
        raise PrimaryUnavailable(f"no hh/renal.py under {root}")
    done = subprocess.run(
        [sys.executable, "-B", "-c", code, *arguments],
        cwd=root, input=stdin, capture_output=True, text=True, timeout=120,
    )
    if done.returncode != 0:
        raise PrimaryUnavailable(done.stderr.strip().splitlines()[-1] if done.stderr else "primary failed")
    return done.stdout


def generate(out: Path, steps: int, root: Path = DEFAULT_ROOT) -> tuple[Path, Path]:
    """Let the primary write renal.csv and summary.json with the given steps."""
    _run(root, _SIMULATE, [str(Path(out).resolve()), str(steps)])
    return Path(out) / "renal.csv", Path(out) / "summary.json"


def cycle(bed: dict, options: dict, root: Path = DEFAULT_ROOT) -> dict:
    """Run one branch with arbitrary parameters; returns rows/stats or an error."""
    request = json.dumps({"bed": bed, "options": options})  # NaN and Infinity survive json here
    return json.loads(_run(root, _CYCLE, [], request))


def split(rl: float, rr: float, options: dict, root: Path = DEFAULT_ROOT) -> dict:
    """Steady parallel split under fixed pressure or fixed total flow."""
    return json.loads(_run(root, _SPLIT, [], json.dumps({"rl": rl, "rr": rr, "options": options})))
