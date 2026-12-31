"""Run negative controls entirely in memory against the R3 record verifier."""
import copy
import json
from unittest.mock import patch

import verify as record


def controls():
    here = record.HERE
    replay = record.read(here/"evidence/replay.json")
    comparison = record.read(here/"evidence/comparison.json")
    full, minimal = (record.read(here/"evidence"/(k+".json")) for k in ("tests", "minimal"))
    config = record.read(record.EX/"study.json")
    browser, exports = (record.read(here/"platform"/(k+".json")) for k in ("browser", "exports"))
    out = {}

    def reject(case, run, *args):
        try:
            run(*args)
        except ValueError as exc:
            out[case] = str(exc)
        else:
            raise RuntimeError("accepted altered evidence " + case)

    record.stage_list(replay)
    record.inventory(full, minimal)
    record.ledger(config, comparison)
    record.decisions(config)
    record.page_evidence(replay, comparison, browser, exports)
    record.sensor_summary(replay, comparison)
    altered = copy.deepcopy(replay)
    altered["stages"].pop(8)
    reject("missing_stage_with_PASS", record.stage_list, altered)
    altered = copy.deepcopy(full)
    altered["passed"] -= 1
    altered["skipped"][full["ids"][0]] = "not available"
    reject("skipped_full_test", record.inventory, altered, minimal)
    altered = copy.deepcopy(exports)
    altered["checks"]["high-plus5"]["physics_sha256"] = "0"*64
    reject("changed_physics_under_offset", record.page_evidence, replay, comparison, browser, altered)
    altered = copy.deepcopy(browser)
    altered["downloads"]["high-field.csv"]["sha256"] = "1"*64
    reject("changed_export", record.page_evidence, replay, comparison, altered, exports)
    altered = copy.deepcopy(replay)
    sensors = altered["exploratory_sensors"]
    sensors["successful_starts"] = sensors["total_starts"]
    reject("hidden_failed_start", record.sensor_summary, altered, comparison)
    rows = record.records("ledgers.csv")
    with patch.object(record, "records", return_value=rows[:-1]):
        reject("omitted_balance", record.ledger, config, comparison)
    rows[0]["prefix_rel"] = "0"
    with patch.object(record, "records", return_value=rows):
        reject("altered_prefix", record.ledger, config, comparison)
    decision = record.records("decision.csv")
    k = next(i for i, row in enumerate(decision) if row["decision"] == "ambiguous")
    decision[k]["decision"] = "0D"
    with patch.object(record, "records", return_value=decision):
        reject("overlooked_clock_ambiguity", record.decisions, config)
    return dict(unmodified_checks="PASS", scope="in-memory evidence controls only", rejected=out)


if __name__ == "__main__":
    print(json.dumps(controls(), indent=2, sort_keys=True, allow_nan=False))
