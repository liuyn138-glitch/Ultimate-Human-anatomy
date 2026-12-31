"""Compare to the frozen cloud pilot in a separate reviewed checkout only.

Invoked explicitly after the independent calculation. Never calls fetch(), main()
or pilot(). The reviewed comparison functions accept only supplied arrays.
"""
from hashlib import sha256
from pathlib import Path
import subprocess
import sys

import numpy as np

from hh.r5a import CFG, CHANNELS, require, strict_load
from hh.r5a.synthetic import row_fixture, row_test


def load_reference(base):
    folder = Path(base).resolve()
    require(folder != Path(__file__).resolve().parents[2], "isolate previous code first")

    def git(*args):
        return subprocess.check_output(["git", "-C", str(folder), *args], text=True).strip()

    require(git("rev-parse", "HEAD") == CFG["base"] and not git("status", "--porcelain"),
            "expected clean reviewed base")
    require(git("rev-parse", "HEAD:validation") == "b07ed2cc70b3b4380e5dab54ccfd7f780c898900", "wrong tree")
    source = folder/"validation"
    require(sha256((source/"renal_pulse.py").read_bytes()).hexdigest() ==
            "4cc05d3f531535a4fd400be1f4257a566c427d23d52af071bbfac0fbd2851718", "wrong pilot")
    sys.path.insert(0, str(source))
    import renal_pulse as old
    for name in ("renal_pulse", "spec", "check", "dataset", "conservation",
                 "discrete_reference", "analytical_reference"):
        require(Path(sys.modules[name].__file__).resolve() == (source/(name+".py")).resolve(), name)
    return old


def verify_fixture(base):
    own = row_test()["errors"]
    p, q, shuffled, shifted = row_fixture()
    old = load_reference(base)
    transfer = old.transfer(p[:100], q[:100], .31)
    Y = old.fit(transfer, "resistance").admittance(transfer)
    replay = {key: old.prediction_error(p[100:], target, Y)
              for key, target in (("paired", q[100:]), ("shuffle", shuffled), ("phase", shifted))}
    ones = np.ones_like(p[100:])
    replay["template"] = old.prediction_error(ones, q[100:], q[:100, 1:].mean(axis=0))
    difference = max(abs(replay[key]-own[key]) for key in own)
    require(difference < 1.e-13, "pilot and independent scoring differ on the fixture")
    return dict(independent=own, pilot=replay, max_abs=difference, reviewed_base=CFG["base"])


def replay_old(old, P, Q, period):
    """Trace each legacy solver return, without modifying the previous author's fit."""
    per_model = {}
    last = None

    def watch(frame, event, arg):
        nonlocal last
        if frame.f_code is not old.fit.__code__:
            return None
        current = frame.f_locals.get("found")
        if current is not None and last is not current:
            finite = bool(np.isfinite(current.cost) and np.isfinite(current.x).all())
            per_model.setdefault(frame.f_locals["model"], []).append(dict(
                success=bool(current.success), finite=finite, nfev=int(current.nfev),
                termination=int(current.status), cost=float(current.cost) if finite else None,
                x=current.x.tolist() if finite else None))
            last = current
        return watch

    previous = sys.gettrace()
    try:
        sys.settrace(watch)
        whole = old.compare(P, Q, period)
    finally:
        sys.settrace(previous)
    require(len(per_model) == 4 and all(len(s) == 24 for s in per_model.values()), "incomplete observer")
    n = len(P)//2
    R = float(P[:n, 0].real.mean()/Q[:n, 0].real.mean())
    h = old.transfer(P[:n], Q[:n], period)
    fixed = {}
    for name, result in whole["models"].items():
        sigma = CFG["fitting"]["soft_sigma"]
        ratio = result.get("dynamic_over_static", 1.)
        tie = np.log(ratio)/sigma if old.MODELS[name][1] else 0.
        if name == "resistance":
            H = np.full(len(h.omega), 1./R)
        else:
            Rp = result["rp_share"]*R
            Rd = ratio*R-Rp
            H = np.exp(-1j*h.omega*result["delay_ms"]*.001)/(
                Rp+Rd/(1.+1j*h.omega*Rd*result["compliance"])+1j*h.omega*result["inertance"])
        train = old.prediction_error(P[:n], Q[:n], H)
        structure = np.linalg.norm((H-h.admittance)*h.weight)
        require(abs(np.hypot(structure, tie)-result["misfit"]) < 1.e-10, "pilot loss decomposition")
        starts = per_model.get(name, [])
        chosen = None
        if starts:
            chosen = min((s["cost"], j) for j, s in enumerate(starts) if s["finite"])[1]
        fixed[name] = dict(test_E=result["error"], training_E=train, structured_loss_norm=float(structure),
                           legacy_misfit=result["misfit"], soft_residual=float(tie),
                           penalty_sse=float(tie*tie), sum_R_over_static=ratio, selected=chosen,
                           starts=starts, C=result.get("compliance"))
    return whole, dict(static_R=R, models=fixed, free_E=whole["without_structure"])


def exact_variant(P, Q, period, *, selected):
    """Re-fit the contract. With selected=False use every bin, like the pilot."""
    from hh.r5a.fit import selection, optimize, response
    from hh.r5a.score import score
    n = len(P)//2
    R = float(P[:n, 0].real.mean()/Q[:n, 0].real.mean())
    mask, free, pp, yy, _ = selection(P[:n, 1:], Q[:n, 1:], period)
    if not selected:
        mask = np.ones_like(mask)
    require(np.isfinite(free[mask]).all(), "undefined variant")
    w = np.arange(1, len(mask)+1)*(2*np.pi/period)
    x, detail = optimize("RCR", R, w[mask], np.sqrt(pp[mask]/yy[mask].sum()), free[mask])
    if x is None:
        return detail
    est = np.column_stack((P[:, 0]/R, P[:, 1:]*response(x, w, R)[0]))
    T = Q[:n].mean(axis=0)
    train = score(est[:n], Q[:n], T, mask)["values"]
    test = score(est[n:], Q[n:], T, mask)["values"]
    return dict(R=R, period=period, training_E=train["E"], test_E=test["E"], test_all10=test["E_all10"],
                retained_k=(np.flatnonzero(mask)+1).tolist(), **detail)


def audit_716(base, folder, independent):
    from .source import read_development
    from hh.r5a.beats import harmonics
    p, q, part, _ = read_development(folder)
    observed = verify_fixture(base)
    old = load_reference(base)
    record = strict_load((base/"reports/claude/results/r5_pilot.json").read_bytes())
    require(record["rabbit"] == "716" and record["segment"] == "baseline", "not the permitted pilot")
    raw = harmonics(p, part.edges)
    old_p = old.beats(p, part.edges)
    t = float(np.median(np.diff(part.edges))/1000)
    out = dict(schema="healthhub.r5a.legacy.v1", source_kind="development", subject="716",
               fixture=observed, channels={}, legacy_period_s=t, training_period_s=part.period)
    for ch in CHANNELS:
        old_q = old.beats(q[ch], part.edges)
        y = harmonics(q[ch], part.edges)
        whole, fit = replay_old(old, old_p, old_q, t)
        pilot = record["kidneys"][ch]
        differences = {name: row["error"]-pilot["models"][name]["error"]
                       for name, row in whole["models"].items()}
        differences["free"] = whole["without_structure"]-pilot["without_structure"]
        require(pilot["beats"] == part.n, "pilot count")
        # One deliberately corrupted *first test sample* enters the last legacy training slope.
        altered = q[ch].copy()
        altered[part.cut] += 1.
        earlier = old.beats(altered, part.edges[:part.half+1])
        delta = np.abs(earlier-old_q[:part.half])
        new = harmonics(altered[:part.cut], part.edges[:part.half+1])
        require(np.array_equal(y[:part.half], new) and np.max(delta) > 0., "boundary negative control")
        variants = dict(exact_tie=exact_variant(old_p, old_q, t, selected=False),
                        training_period=exact_variant(old_p, old_q, part.period, selected=False),
                        half_open_raw=exact_variant(raw, y, part.period, selected=False),
                        selected=exact_variant(raw, y, part.period, selected=True))
        reference = independent["splits"]["archive"]["channels"][ch]["scores"]["RCR"]["values"]["E"]
        require(abs(variants["selected"]["test_E"]-reference) < 1.e-10, "analysis disagreement")
        out["channels"][ch] = dict(legacy=fit, legacy_E_minus_published=differences,
            boundary=dict(added_test_ml_s=1, old_max_training_change_ml_s=float(delta.max()),
                          old_changed_training_beats=int(np.any(delta > 0., axis=1).sum()),
                          new_changed_training_beats=int(np.any(y[:part.half] != new, axis=1).sum())),
            variants=variants)
    return out
