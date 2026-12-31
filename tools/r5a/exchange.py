"""Finite, keyed long tables. A missing observation must have an explicit reason."""
import csv
from io import StringIO
import math

from hh.r5a import CHANNELS, CONFIG_HASH, encode, require, strict_load

SCHEMA = "healthhub.r5a.metric.v1"
COLUMNS = ("schema", "source_kind", "subject", "channel", "split", "model", "metric",
           "value", "unit", "status", "reason", "config_sha256")
STATUS = ("OK", "INVALID", "UNAVAILABLE", "FAILED", "WEAK", "NOT_APPLICABLE")
UNITS = {"Rp": "mmHg s/mL", "Rd": "mmHg s/mL", "C": "mL/mmHg", "L": "mmHg s^2/mL",
         "delay_ms": "ms", "frequency_hz": "Hz", "period_s": "s", "R": "mmHg s/mL"}


def check(rows):
    identities = set()
    for row in rows:
        require(set(row) == set(COLUMNS) and row["schema"] == SCHEMA and
                row["config_sha256"] == CONFIG_HASH, "invalid schema or configuration")
        for k in COLUMNS:
            if k != "value":
                s = row[k]
                require(type(s) is str and (s.strip() or k == "reason") and
                        not any(c in s for c in "\n\r\0") and
                        not s.lstrip().startswith(("=", "+", "-", "@")), "invalid text field "+k)
        require(row["source_kind"] in ("development", "synthetic") and
                (row["subject"] == "716") == (row["source_kind"] == "development"), "source mismatch")
        require(row["channel"] in (*CHANNELS, "system", "equal"), "unknown channel")
        key = tuple(row[k] for k in COLUMNS[1:7])
        require(key not in identities, "duplicate result key "+repr(key))
        identities.add(key)
        v, state = row["value"], row["status"]
        require(state in STATUS, "unknown result state")
        if state != "OK":
            require(bool(row["reason"].strip()) and v is None, "missing reason or invalid numeric value")
        else:
            require(type(v) in (float, int, bool) and math.isfinite(v), "invalid numeric value")
    require(identities, "empty table")


def export(rows):
    rows = sorted(rows, key=lambda r: tuple(r[k] for k in COLUMNS[1:7]))
    check(rows)
    stream = StringIO(newline="")
    writer = csv.DictWriter(stream, COLUMNS, lineterminator="\n")
    writer.writeheader()
    for row in rows:
        v = row["value"]
        writer.writerow(dict(row, value="" if v is None else encode(v).decode().strip()))
    raw = stream.getvalue().encode()
    require(read_csv(raw) == rows, "CSV changed values")
    return encode(rows), raw


def read_csv(raw):
    reader = csv.DictReader(StringIO(raw.decode(), newline=""))
    require(tuple(reader.fieldnames or ()) == COLUMNS, "wrong CSV header")
    rows = []
    for row in reader:
        require(set(row) == set(COLUMNS) and None not in row.values(), "wrong CSV width")
        val = row["value"]
        row["value"] = strict_load(val) if val else None
        rows.append(row)
    check(rows)
    return rows


class Table:
    def __init__(self, kind):
        self.rows = []
        self.kind = kind

    def add(self, subject, split, ch, model, metric, value, unit="1", status="OK", reason=""):
        self.rows.append(dict(zip(COLUMNS, (SCHEMA, self.kind, subject, ch, split, model, metric,
                                           value, unit, status, reason, CONFIG_HASH), strict=True)))

    def pair(self, subject, split, result):
        """Emit both flanking channels even when one has failed."""
        def put(ch, model, metric, v, unit="1", reason="undefined denominator"):
            self.add(subject, split, ch, model, metric, v, unit,
                     "OK" if v is not None else "UNAVAILABLE", "" if v is not None else reason)

        for ch in CHANNELS:
            c = result.get("channels", {}).get(ch, result)
            if c["status"] != "OK":
                self.add(subject, split, ch, "input", "E", None, "1", c["status"], c["reason"])
                continue
            tr = c["training"]
            for key in ("period_s", "R", "kept_p_fraction", "kept_q_fraction"):
                put(ch, "training", key, tr[key], UNITS.get(key, "1"))
            for row in tr["harmonics"]:
                for key in ("frequency_hz", "keep", "p_fraction", "q_fraction", "coherence"):
                    self.add(subject, split, ch, "mask", "k%d.%s" % (row["k"], key), row[key],
                             UNITS.get(key, "1"), "OK" if row[key] is not None else "UNAVAILABLE",
                             ", ".join(row["reasons"]) if key in ("keep", "coherence") else "")
            for m, detail in tr["models"].items():
                if detail["status"] != "OK":
                    self.add(subject, split, ch, m, "E", None, "1", detail["status"], detail["reason"])
                    continue
                for key in ("train_sse", "penalty_sse", "structure_sse", "rank"):
                    if key in detail:
                        put(ch, m, key, detail[key])
                for key, v in detail.get("parameters", {}).items():
                    put(ch, m, key, v, UNITS.get(key, "1"))
            for m, detail in c["scores"].items():
                for key, v in detail["values"].items():
                    put(ch, m, key, v, reason=detail["missing"].get(key, ""))
                state = detail["tracking"]
                self.add(subject, split, ch, m, "tracking", state["supported"],
                         "1", state["status"], state.get("reason", ""))
                for mode, metrics in detail["controls"].items():
                    for key, value in metrics.items():
                        if isinstance(value, dict):
                            for q in ("median", "q95", "q025", "q975"):
                                put(ch, m, mode+"."+key+"."+q, value[q])
                        else:
                            put(ch, m, mode+"."+key, value)
        equal = result.get("equal", {})
        for m, detail in equal.get("values", {}).items():
            for key, v in detail.items():
                put("equal", m, key, v, reason="unavailable in at least one channel")
        d = equal.get("direction", {})
        for key in ("D", "engineering", "strict", "margin_R", "margin_free"):
            put("equal", "RCR", key, d.get(key), reason=d.get("reason", "incomplete pairing"))
        state = equal.get("tracking")
        flags = [r for r in self.rows if r["subject"] == subject and r["split"] == split
                 and r["model"] == "RCR" and r["metric"] == "tracking"]
        weak = len(flags) == 2 and "WEAK" in {f["status"] for f in flags}
        self.add(subject, split, "equal", "RCR", "tracking", state, "1",
                 "OK" if state is not None else "WEAK" if weak else "UNAVAILABLE",
                 "" if state is not None else "weak variation" if weak else "incomplete assessment")
        for size, detail in result.get("paired_resampling", {}).get("durations_beats", {}).items():
            for key, stats in detail.items():
                for q in ("q025", "median", "q975"):
                    put("equal", "paired", "B"+size+"."+key+"."+q, stats[q], reason="degenerate draw")

    def experiments(self, summary):
        for case, data in summary["cases"].items():
            self.pair(case, "chronological", data)
        for key, value in summary["row_fixture"]["errors"].items():
            self.add("row_fixture", key, "system", "R" if key != "template" else key, "E", value)
        for key, problem in summary["failures"].items():
            self.add("invalid", key, "system", "diagnostic", "E", None, "1",
                     problem["status"], problem["reason"])
        for cond in summary["sweep"]:
            action = cond["factor"]+"="+str(cond["level"])
            for key, value in cond.items():
                if key in ("factor", "level", "model"):
                    continue
                unit = "ms" if key.startswith("fitted_delay_ms_") and not key.endswith("_n") else "1"
                self.add("sweep", action, CHANNELS[0], cond["model"], key, value, unit,
                         "OK" if value is not None else "UNAVAILABLE",
                         "" if value is not None else "no valid trials")
        for i, row in enumerate(summary["one_tone"]["examples"]):
            for key, v in row.items():
                self.add("one_tone", "solution_"+str(i), CHANNELS[0], "delay", key, v,
                         UNITS.get(key, "1"))
        for name, scores in summary["state"].items():
            for model, row in scores.items():
                for key in ("within", "raw"):
                    self.add("state", name, "system", model, "E."+key, row[key])
        for ch, metrics in summary["phase_only"].items():
            for model, row in metrics.items():
                for key in ("E", "S_c", "S_delta"):
                    self.add("shared_jitter", "chronological", ch, model, key, row[key])

    def supplement(self, summary):
        for name, split in summary["splits"].items():
            if split["status"] != "OK":
                self.add("716", name+".post", "system", "supplement", "E", None,
                         "1", split["status"], split["reason"])
                continue
            for kind in ("beats", "models", "timing"):
                def values(ch):
                    obj = split["channels"][ch]
                    return obj["beats"] if kind == "beats" else obj["fixed_windows"][kind]

                for model in values(CHANNELS[0]):
                    keys = ("E", "S_c", "S_delta", "common_error", "center_error", "gain") \
                        if kind == "beats" else ("raw", "within")
                    for key in keys:
                        pair = [values(ch)[model][key] for ch in CHANNELS]
                        both = None if None in pair else sum(pair)/2
                        for ch, v in zip((*CHANNELS, "equal"), (*pair, both), strict=True):
                            m = "offset_"+model+"ms" if kind == "timing" else model
                            self.add("716", name+".post."+kind, ch, m, key, v, "1",
                                     "OK" if v is not None else "UNAVAILABLE",
                                     "" if v is not None else "degenerate denominator")
