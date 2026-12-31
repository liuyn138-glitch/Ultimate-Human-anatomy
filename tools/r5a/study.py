"""Deterministic study runners. No real records in the synthetic path."""
from hashlib import sha256
from pathlib import Path

import numpy as np

from hh.r5a import (CFG, CHANNELS, CONFIG_HASH, MODELS, PLAN, encode, require,
                    require_record_access, strict_load)
from hh.r5a.analysis import analyze_spectra
from hh.r5a.counterexamples import failures, one_tone
from hh.r5a.explore import DIGEST, dev_supplement, independent_reference, phase_counterexample
from hh.r5a.score import pairing
from hh.r5a.synthetic import common_clock, example, row_fixture, row_test
from . import sweep
from .exchange import Table, export

CASES = ("high", "low", "independent")


def cartesian(a):
    require(np.isfinite(a).all(), "non-finite fixture")
    return np.stack((a.real, a.imag), axis=-1).tolist()


def fixture(p, q, period, locks):
    """All numbers here are generated. Never serialize a real-record lock."""
    def model(ch):
        obj = locks[ch]
        obj.verify()
        tr = obj.model
        return dict(R=tr.R, keep=tr.mask.tolist(), template=cartesian(tr.template),
                    H={m: cartesian(h) for m, h in tr.transfers.items()})

    return dict(P=cartesian(p), Q={ch: cartesian(q[ch]) for ch in CHANNELS},
                fit={ch: model(ch) for ch in CHANNELS}, train=len(p)//2, period_s=period)


def validate_pair(result):
    require(result["status"] == "OK" and result["paired_resampling"]["status"] == "OK",
            "missing joint outcome")
    for ch in CHANNELS:
        c = result["channels"][ch]
        require(c["status"] == "OK" and set(MODELS) <= set(c["scores"]) and
                all(c["scores"][m]["values"]["E"] is not None for m in MODELS),
                "incomplete required model set")
        require(all(result["leakage"][ch].values()), "test-flow leakage")


class Package:
    def __init__(self, directory, kind):
        self.directory, self.kind, self.files = Path(directory), kind, {}
        self.directory.mkdir(parents=True, exist_ok=False)

    def save(self, name, content):
        path = self.directory/name
        require(path.parent == self.directory and name not in self.files, "unsafe output")
        with path.open("xb") as stream:
            stream.write(content)
        self.files[name] = dict(sha256=sha256(content).hexdigest(), bytes=len(content))

    def json(self, name, data):
        payload = encode(data)
        require(encode(strict_load(payload)) == payload, "JSON round trip failed")
        self.save(name+".json", payload)

    def finish(self, table):
        data, csv = export(table.rows)
        self.save(self.kind+"-metrics.json", data)
        self.save(self.kind+"-metrics.csv", csv)
        self.json(self.kind+"-index", dict(schema="healthhub.r5a.bundle.v1", source_kind=self.kind,
                  config_sha256=CONFIG_HASH, supplementary_sha256=DIGEST, metric_rows=len(table.rows),
                  files=dict(self.files)))
        return dict(source_kind=self.kind, files=len(self.files), metrics=len(table.rows),
                    status="COMPUTED", confirmation=False)


def synthetic(out, workers):
    dest = Package(out, "synthetic")
    report = dict(schema="healthhub.r5a.synthetic.v1", source_kind="synthetic", config_sha256=CONFIG_HASH,
                  protocol_commit=PLAN, supplementary_sha256=DIGEST, row_fixture=row_test(),
                  common_clock=common_clock(), cases={})
    pressure, flow, shuffled, shifted = row_fixture()
    order, angles, blocks = pairing(CFG["synthetic"]["beats"]//2)
    fixed = dict(schema="healthhub.r5a.fixtures.v1", source_kind="synthetic", config_sha256=CONFIG_HASH,
                 convention="DC, k1..10, [real,imag]; reconstruction uses +i",
                 fixture=dict(P=cartesian(pressure), Q=cartesian(flow), shuffled=cartesian(shuffled),
                              shifted=cartesian(shifted), train=100),
                 pairing=dict(shuffle=order.tolist(), theta=angles.tolist(), first_block=blocks[0].tolist()),
                 cases={})
    for name in CASES:
        args = example(name)
        result, locks = analyze_spectra(*args)
        report["cases"][name] = result
        validate_pair(result)
        fixed["cases"][name] = fixture(*args, locks)
    dest.json("fixtures", fixed)
    report.update(state=independent_reference(), phase_only=phase_counterexample(),
                  failures=failures(), one_tone=one_tone())
    runs = sweep.run(workers)
    dest.json("sweep", dict(schema="healthhub.r5a.sweep.v1", config_sha256=CONFIG_HASH,
                            source_kind="synthetic", trials=runs))
    report["sweep"] = sweep.describe(runs)
    dest.json("synthetic", report)
    table = Table("synthetic")
    table.experiments(report)
    require(len(runs) == len(sweep.jobs()) and all(t["status"] == "OK" for t in runs),
            "incomplete sweep, see sweep.json")
    return dest.finish(table)


def development(out, directory, base=None):
    """Suspended. Keep the historical workflow for review."""
    require_record_access()
    from .development import run
    from .reference import run as verify
    dest = Package(out, "development")
    primary = run(directory)
    dest.json("development", primary)
    table = Table("development")
    for name, result in primary["splits"].items():
        table.pair("716", name, result)
        validate_pair(result)
    direct = verify(directory, primary)
    dest.json("reference", direct)
    if base is not None:
        from .legacy import audit_716
        dest.json("pilot", audit_716(Path(base), directory, primary))
    post = dev_supplement(directory)
    dest.json("supplement", post)
    table.supplement(post)
    require(all(k["status"] == "OK" for k in post["splits"].values()), "failed supplement")
    return dest.finish(table)
