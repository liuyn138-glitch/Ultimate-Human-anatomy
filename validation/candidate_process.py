"""R5B amendment 1: runs a candidate in isolation and checks the form of every answer.

The messages are those of forecast_adapter.py. New: a time limit for every answer, a check of
the form of every record, an empty environment, and a closed box around the process.

The box (Linux namespaces) has no network, shows no other process, and is read-only except for
empty temporary folders that disappear with the process. Home folders, temporary folders and the
repository of the evaluator are covered; only the folder of the candidate is visible, as
/mnt/candidate. The process has no capabilities, so it cannot lift the covers.
"""

from __future__ import annotations

import functools
import json
import math
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

from forecast_adapter import HORIZONS
from forecast_cases import CHANNELS, CUTOFF, NOMINAL, RATE, Unit

ROOT = Path(__file__).resolve().parent.parent
INSIDE = "/mnt/candidate"
COVERED = ("/tmp", "/var/tmp", "/run", "/home", "/root", "/srv", "/media")
DEVICES = ("null", "zero", "full", "random", "urandom")
ENVIRONMENT = {"PATH": "/usr/local/bin:/usr/bin:/bin", "LANG": "C.UTF-8", "HOME": "/tmp", "TMPDIR": "/tmp", "PYTHONDONTWRITEBYTECODE": "1",
               "OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1"}
PATIENCE, LONGEST_RUN, LONGEST_LINE = 120.0, 1800.0, 50_000_000   # seconds per answer, seconds per run, characters
FIELDS = {"origin": str, "announced": int, "last_input": int, "valid": bool, "values": dict, "input": str, "previous": str, "seal": str}


class TransportError(RuntimeError):
    """The candidate did not keep the interface; nothing it said is used."""


# --------------------------------------------------------------------------
# The box
# --------------------------------------------------------------------------

def within(path: str, folders: tuple[str, ...] | list[str]) -> bool:
    return any(path == f or path.startswith(f.rstrip("/") + "/") for f in folders)


def boxed(command: list[str], root: Path, expose: tuple[str, ...] = ()) -> list[str]:
    """The command inside the box. expose: further folders that it may read, for example its Python."""
    root, q = root.resolve(), shlex.quote
    covers = [c for c in COVERED if os.path.isdir(c)] + ([] if within(str(ROOT), COVERED) else [str(ROOT)])
    shown = [p for p in dict.fromkeys(str(Path(e).resolve()) if not Path(e).is_symlink() else str(e) for e in expose) if within(p, covers)]
    lines = ["set -e", "mount --rbind / /", "for m in $(cut -d' ' -f5 /proc/self/mountinfo); do mount -o remount,bind,ro \"$m\" 2>/dev/null || true; done",
             "mount -t tmpfs -o size=16m,mode=755 none /mnt", f"mkdir {INSIDE}", f"mount --bind {q(str(root))} {INSIDE}", f"mount -o remount,bind,ro {INSIDE}"]
    for i, p in enumerate(shown):
        lines += [f"mkdir /mnt/{i}", f"mount --bind {q(p)} /mnt/{i}"]
    lines += ["mkdir /mnt/dev", "mount -t tmpfs -o mode=755 none /mnt/dev", "mkdir -m 1777 /mnt/dev/shm", "ln -s /proc/self/fd /mnt/dev/fd"]
    lines += [f"touch /mnt/dev/{d}; mount --bind /dev/{d} /mnt/dev/{d}" for d in DEVICES] + ["mount --rbind /mnt/dev /dev"]
    lines += [f"mount -t tmpfs -o size=512m,mode=1777 none {q(c)}" for c in covers]
    for i, p in enumerate(shown):
        lines += [f"mkdir -p {q(p)}", f"mount --bind /mnt/{i} {q(p)}", f"mount -o remount,bind,ro {q(p)}", f"umount /mnt/{i}"]
    inner = [INSIDE + a[len(str(root)):] if within(a, [str(root)]) else a for a in command]
    lines += ["mount -o remount,ro /mnt", f"cd {INSIDE}", "unset OLDPWD", "exec setpriv --no-new-privs --bounding-set=-all --inh-caps=-all --ambient-caps=-all -- " + " ".join(map(q, inner))]
    return ["unshare", "--user", "--map-root-user", "--net", "--ipc", "--uts", "--pid", "--fork", "--kill-child", "--mount", "--propagation", "private", "--mount-proc", "sh", "-c", "\n".join(lines)]


@functools.lru_cache(1)
def box_available() -> bool:
    if sys.platform != "linux" or not (shutil.which("unshare") and shutil.which("setpriv")):
        return False
    return subprocess.run(boxed(["true"], ROOT / "validation"), env=ENVIRONMENT, capture_output=True).returncode == 0


# --------------------------------------------------------------------------
# Messages
# --------------------------------------------------------------------------

def refuse(token: str) -> None:
    raise ValueError(f"{token} is not JSON")


def defect(record: object) -> str | None:
    """Why a record cannot be read; its content is judged later."""
    if not isinstance(record, dict):
        return "a record is not an object"
    for name, kind in FIELDS.items():
        if not isinstance(record.get(name), kind) or kind is int and isinstance(record[name], bool):
            return f"field {name} is missing or has the wrong type"
    if "reason" not in record or "model" not in record or not isinstance(record["reason"], (str, type(None))):
        return "field reason or model is missing or has the wrong type"
    for channel, by in record["values"].items():
        if channel not in CHANNELS or not isinstance(by, dict):
            return f"unknown channel {channel!r}"
        for horizon, row in by.items():
            if horizon not in HORIZONS or not isinstance(row, dict) or not all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in row.values()):
                return f"unreadable values for {channel}, {horizon}"
    return None


class Process:
    """A candidate behind a pipe, with a guard that ends it when an answer takes too long."""

    def __init__(self, command: list[str], root: Path, expose: tuple[str, ...], patience: float, box: bool) -> None:
        self.patience, self.errors, self.start = patience, tempfile.TemporaryFile(), time.monotonic()
        try:
            self.process = subprocess.Popen(boxed(command, root, expose) if box else command, cwd=None if box else root, env=ENVIRONMENT, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.errors, text=True, encoding="utf-8")
        except OSError as error:
            raise TransportError(f"the candidate cannot be started: {error.strerror}") from error
        self.deadline, self.expired, self.over = math.inf, False, threading.Event()
        threading.Thread(target=self.guard, daemon=True).start()

    def guard(self) -> None:
        while not self.over.wait(0.1):
            if time.monotonic() > self.deadline:
                self.expired = True
                self.process.kill()
                return

    def ask(self, message: dict, expected: str) -> dict:
        self.deadline = min(time.monotonic() + self.patience, self.start + LONGEST_RUN)
        try:
            self.process.stdin.write(json.dumps(message, allow_nan=False) + "\n")
            self.process.stdin.flush()
            line = self.process.stdout.readline(LONGEST_LINE)
            if not line.endswith("\n"):
                raise TransportError(f"no answer within {self.patience:g} s to {message['type']}" if self.expired else f"the process ended or sent no complete line after {message['type']}")
            answer = json.loads(line, parse_constant=refuse)
        except (OSError, ValueError) as error:
            raise TransportError(f"no answer within {self.patience:g} s to {message['type']}" if self.expired else f"unreadable answer to {message['type']}: {error}") from error
        finally:
            self.deadline = math.inf
        if not isinstance(answer, dict) or answer.get("type") != expected:
            raise TransportError(f"expected {expected} after {message['type']}")
        return answer

    def stop(self) -> None:
        self.over.set()
        self.process.kill()
        self.process.wait()
        for stream in (self.process.stdin, self.process.stdout, self.errors):
            try:
                stream.close()
            except OSError:
                pass


def collect(command: list[str], unit: Unit, chunk: int = 1, name: str | None = None, root: Path | None = None, expose: tuple[str, ...] = (), patience: float = PATIENCE, box: bool | None = None) -> list[dict]:
    """Stream one unit to a fresh process and return its records.

    The first half goes in messages of 1000 samples, the second half in messages of chunk samples.
    With one sample per message a record must come back before the next sample exists for the
    candidate. box=None takes the closed box where the system offers it.
    """
    if root is None:
        root = ROOT / "validation"
    if command[0] == sys.executable:                    # the evaluator's own Python, in the tests
        expose = (*expose, sys.prefix, sys.base_prefix)
    process, ledger = Process(command, root, expose, patience, box_available() if box is None else box), []
    try:
        process.ask({"type": "open", "unit": name or unit.name, "rate": RATE, "nominal": NOMINAL, "cutoff": CUTOFF, "channels": list(CHANNELS), "horizons": list(HORIZONS),
                     "training_flow": {c: unit.flow[i, :CUTOFF].tolist() for i, c in enumerate(CHANNELS)}}, "ready")
        for first in [*range(0, CUTOFF, 1000), *range(CUTOFF, len(unit.pressure), chunk)]:
            values = unit.pressure[first:first + (1000 if first < CUTOFF else chunk)].tolist()
            records = process.ask({"type": "pressure", "first": first, "values": [v if math.isfinite(v) else None for v in values]}, "records").get("records")
            if not isinstance(records, list):
                raise TransportError("the answer holds no list of records")
            for record in records:
                problem = defect(record)
                if problem is None and not first <= record["announced"] < first + len(values):
                    problem = f"record for sample {record['announced']} came with samples {first} to {first + len(values) - 1}"
                if problem is None and record["announced"] < CUTOFF:
                    problem = "record before the cutoff"
                if problem:
                    raise TransportError(problem)
                ledger.append(record)
        process.ask({"type": "close"}, "closed")
    finally:
        process.stop()
    return ledger
