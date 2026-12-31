"""Strict reader and writer for the benchmark CSV and summary JSON.

The reader never repairs data. Every deviation is returned as a Problem with a
stable error code so that callers can report all of them at once.
"""

from __future__ import annotations

import csv
import hashlib
import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, Sequence

from discrete_reference import transfer_solution
from spec import CASES, COLUMNS, DRIVE, SCHEMA, SCHEME, SIDES, STEPS, TOL_TIME

NUMERIC = COLUMNS[3:]
MAX_LISTED = 5


class InputError(Exception):
    """The input cannot be read at all (missing file, wrong encoding, bad JSON)."""


@dataclass(frozen=True)
class Problem:
    code: str
    message: str
    where: str = ""


@dataclass
class Table:
    """Parsed rows plus every structural problem found while parsing."""

    rows: list[dict] = field(default_factory=list)
    problems: list[Problem] = field(default_factory=list)
    # Branches that are complete, unique, ordered and finite, keyed (case, side).
    branches: dict[tuple[str, str], list[dict]] = field(default_factory=dict)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _strict_int(text: str) -> int:
    if not text.isascii() or not text.isdigit():
        raise ValueError(text)
    return int(text)


def read_csv(path: Path, steps: int = STEPS) -> Table:
    try:
        with open(path, encoding="utf-8", newline="") as handle:
            raw = list(csv.reader(handle, strict=True))
    except (OSError, UnicodeDecodeError, csv.Error) as error:
        raise InputError(f"cannot read CSV: {error}") from error
    table = Table()
    if not raw or tuple(raw[0]) != COLUMNS:
        found = ",".join(raw[0]) if raw else "(empty file)"
        table.problems.append(Problem("E_HEADER", f"columns differ from the contract: {found}"))
        return table
    clean: dict[tuple[str, str], list[dict]] = {}
    broken: set[tuple[str, str]] = set()
    for line, cells in enumerate(raw[1:], start=2):
        where = f"line {line}"
        if len(cells) != len(COLUMNS):
            table.problems.append(Problem("E_PARSE", f"{len(cells)} cells instead of {len(COLUMNS)}", where))
            continue
        row: dict = dict(zip(COLUMNS, cells))
        key = (row["case"], row["side"])
        if key[0] not in CASES or key[1] not in SIDES:
            table.problems.append(Problem("E_UNKNOWN_KEY", f"unknown branch {key[0]!r}/{key[1]!r}", where))
            continue
        where = f"line {line} ({key[0]}/{key[1]}/step {row['step']})"
        try:
            row["step"] = _strict_int(row["step"])
            for name in NUMERIC:
                row[name] = float(row[name])
        except ValueError as error:
            table.problems.append(Problem("E_PARSE", f"not a number: {error}", where))
            broken.add(key)
            continue
        for name in NUMERIC:
            if not math.isfinite(row[name]):
                table.problems.append(Problem("E_NONFINITE", f"{name} is {row[name]}", where))
                broken.add(key)
        if not 1 <= row["step"] <= steps:
            table.problems.append(Problem("E_UNKNOWN_KEY", f"step outside 1..{steps}", where))
            broken.add(key)
        table.rows.append(row)
        clean.setdefault(key, []).append(row)
    _check_keys(table, clean, broken, steps, len(raw) - 1)
    return table


def _listing(values: Sequence[int]) -> str:
    head = ", ".join(str(v) for v in values[:MAX_LISTED])
    return head + (f" and {len(values) - MAX_LISTED} more" if len(values) > MAX_LISTED else "")


def _check_keys(table: Table, clean: dict, broken: set, steps: int, count: int) -> None:
    expected_rows = steps * sum(len(sides) for sides in CASES.values())
    if count != expected_rows:
        table.problems.append(Problem("E_ROW_COUNT", f"{count} data rows, expected {expected_rows}"))
    runs = []
    for row in table.rows:
        key = (row["case"], row["side"])
        if not runs or runs[-1] != key:
            runs.append(key)
    for case, sides in CASES.items():
        for side in sides:
            key, where = (case, side), f"{case}/{side}"
            rows = clean.get(key, [])
            seen = [row["step"] for row in rows]
            duplicates = sorted({s for s in seen if seen.count(s) > 1}) if len(set(seen)) != len(seen) else []
            missing = sorted(set(range(1, steps + 1)) - set(seen))
            if duplicates:
                table.problems.append(Problem("E_DUPLICATE_ROW", f"repeated steps {_listing(duplicates)}", where))
            if missing:
                table.problems.append(Problem("E_MISSING_ROW", f"missing steps {_listing(missing)}", where))
            if any(b < a for a, b in zip(seen, seen[1:])) or runs.count(key) > 1:
                table.problems.append(Problem("E_ORDER", "rows are not in ascending step order", where))
                broken.add(key)
            late = [row["step"] for row in rows
                    if math.isfinite(row["time_s"])
                    and abs(row["time_s"] - row["step"] * DRIVE.period / steps) > TOL_TIME]
            if late:
                table.problems.append(Problem("E_TIME_GRID", f"time_s != step*T/n at steps {_listing(late)}", where))
            if not duplicates and not missing and key not in broken:
                table.branches[key] = rows


def read_summary(path: Path) -> tuple[dict, list[Problem]]:
    problems: list[Problem] = []

    def reject_constant(name: str) -> float:
        problems.append(Problem("E_NONFINITE", f"non-standard JSON constant {name}", "summary"))
        return math.nan

    def unique(pairs: list[tuple[str, object]]) -> dict:
        names = [name for name, _ in pairs]
        for name in {n for n in names if names.count(n) > 1}:
            problems.append(Problem("E_SUMMARY_SCHEMA", f"duplicate key {name!r}", "summary"))
        return dict(pairs)

    try:
        text = Path(path).read_text(encoding="utf-8")
        data = json.loads(text, parse_constant=reject_constant, object_pairs_hook=unique)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise InputError(f"cannot read summary: {error}") from error
    if not isinstance(data, dict):
        raise InputError("summary must be a JSON object")
    return data, problems


# --------------------------------------------------------------------------
# Writers: used for fault injection and as an independently generated control
# --------------------------------------------------------------------------

def write_csv(path: Path, rows: Iterable[dict], newline: str = "\n") -> None:
    with open(path, "w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, COLUMNS, lineterminator=newline)
        writer.writeheader()
        writer.writerows(rows)


def reference_dataset(steps: int = STEPS) -> tuple[list[dict], dict]:
    """A complete, valid data set generated only from the independent reference."""
    rows: list[dict] = []
    summary: dict = {
        "schema": SCHEMA, "synthetic": True, "steps": steps, "period_s": DRIVE.period,
        "pv_mmHg": DRIVE.pv, "mean_dp_mmHg": DRIVE.mean, "amplitude_mmHg": DRIVE.amplitude,
        "scheme": SCHEME, "cases": {},
    }
    for case, beds in CASES.items():
        summary["cases"][case] = {}
        for side, bed in beds.items():
            states = transfer_solution(bed, DRIVE, steps)
            for k, s in enumerate(states, start=1):
                rows.append({
                    "case": case, "side": side, "step": k, "time_s": k * DRIVE.period / steps,
                    "pa_mmHg": DRIVE.pv + DRIVE.dp_at_step(k, steps), "pv_mmHg": DRIVE.pv,
                    "pc_mmHg": s.pc, "qin_ml_s": s.qin, "qout_ml_s": s.qout,
                    "storage_ml_s": s.storage, "balance_ml_s": s.qin - s.qout - s.storage,
                })
            summary["cases"][case][side] = {
                "bed": {"rp": bed.rp, "rd": bed.rd, "c": bed.c},
                "mean_in": math.fsum(s.qin for s in states) / steps,
                "mean_out": math.fsum(s.qout for s in states) / steps,
                "analytical_mean": DRIVE.mean / bed.total_resistance,
                "periodic_error_mmHg": 0.0,
                "max_abs_balance_ml_s": max(abs(s.qin - s.qout - s.storage) for s in states),
            }
    return rows, summary
