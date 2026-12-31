"""Structural ambiguity and executable failure examples. Uses synthetic subjects only."""
from types import SimpleNamespace

import numpy as np

from . import CFG, CHANNELS, Unavailable, require
from .analysis import compare_locks, forecast, spectral_locks
from .beats import Partition, flows
from .fit import fit
from .score import norm, score
from .synthetic import example, state_solution


def one_tone():
    """Exact, nontrivial continuum of RCR + clock solutions at fixed DC and one tone.

    Let b=R/Rp, u=Rp Rd C / R. Then R H=(1+i b w u)/(1+i w u).
    Keep its magnitude m fixed, solve w u=+sqrt((m^2-1)/(b^2-m^2)),
    choose a clock shift to match the measured phase. No optimization needed.
    """
    s = CFG["synthetic"]
    p, _, T = example("high")
    p[:, 2:] = 0.
    n = len(p)//2
    periods = np.full(len(p), T)
    c = s["truth"][0]
    rp0, rd0, C0 = c["rp"], c["rd"], c["c"]
    r, w = rp0+rd0, 2*np.pi/T
    q = state_solution(p, periods, rp0, rd0, C0)
    h = r*q[0, 1]/p[0, 1]
    m = abs(h)
    rows = []
    for rp in (rp0, rp0/2, rp0/4, 2*rp0):
        b = r/rp
        require(1. < m < b, "infeasible magnitude")
        z = np.sqrt((m*m-1.)/(b*b-m*m))
        delay = (np.arctan(b*z)-np.arctan(z)-np.angle(h))/w
        rd = r-rp
        C = z*r/(w*rp*rd)
        require(C > 0 and abs(delay) <= .05, "infeasible one-tone example")
        y = state_solution(p, periods, rp, rd, C, delay_s=delay)
        # A second, hypothetical excitation breaks the equivalence.
        test = p.copy()
        test[:, 2] = p[:, 1]/2.
        second = state_solution(test, periods, rp, rd, C, delay_s=delay)
        actual = state_solution(test, periods, rp0, rd0, C0)
        rows.append(dict(Rp=rp, Rd=rd, C=float(C), delay_ms=float(1000*delay),
                         E=norm((q-y)[n:, 1:])/norm(q[n:, 1:]),
                         E_second_tone=norm((second-actual)[n:, 2])/norm(actual[n:, 2])))
    obj = forecast(p[:n], q[:n], p[n:], T, models=("RCR", "delay"))
    obj.verify()
    scores = {k: score(y, q[n:], obj.model.template, obj.model.mask)
              for k, y in obj.predictions.items()}
    require(max(row["E"] for row in rows) < 1.e-12, "equivalence broken")
    return dict(known_DC_R=r, period_s=T, normalized_magnitude=float(m),
                examples=rows, fit=obj.report(), scores=scores)


def failures():
    """Run the rejection paths. A silent acceptance fails the diagnostic."""
    p, q, t = example("high")
    n = len(p)//2
    y = q[CHANNELS[0]]
    rows = {}

    def expect(name, call):
        try:
            call()
        except Unavailable as exc:
            rows[name] = dict(value=None, reason=str(exc), status="INVALID")
        else:
            raise AssertionError("unrejected invalid case "+name)

    def train(a, b):
        return fit(a[:n], b[:n], t, models=("RCR",))

    flat = p.copy()
    flat[:, 1:] = 0.
    expect("no_power", lambda: train(flat, y))
    x1, y2 = p.copy(), y.copy()
    x1[:, 2:] = y2[:, 1] = 0.
    expect("no_retained", lambda: train(x1, y2))
    expect("units", lambda: flows(y[:, 0].real, "L/s"))
    expect("interval", lambda: Partition.checked(np.arange(50)*110, 6000))
    first, errors = spectral_locks(p, {CHANNELS[0]: y}, t, models=("RCR",))
    require(set(errors) == {CHANNELS[1]}, "missing target should invalidate exactly one column")
    rows["missing_column"] = dict(status="UNAVAILABLE", value=None, reason=errors[CHANNELS[1]]["reason"])
    obj = first[CHANNELS[0]]
    m = obj.model
    zero = np.zeros_like(y[n:])
    res = score(obj.predictions["RCR"], zero, m.template, m.mask)
    require(res["values"]["E"] is None, "zero denominator")
    rows["denominator"] = dict(status="UNAVAILABLE", value=None, reason=res["missing"]["E"])

    def forced_failure(*args, **kwargs):
        return SimpleNamespace(success=False, status=0, x=np.zeros(2), nfev=1, cost=.1)

    failed = fit(p[:n], y[:n], t, models=("RCR",), optimizer=forced_failure)
    r = failed.report["models"]["RCR"]
    require(r["status"] == "FAILED" and "RCR" not in failed.predict(p[n:]), "accepted failed starts")
    rows["optimizer_injected"] = dict(value=None, status=r["status"], reason=r["reason"],
                                      starts=r["starts"])
    # Create an intentionally altered forecast in an isolated synthetic lock only.
    first, _ = spectral_locks(p, q, t, models=("RCR",))
    first[CHANNELS[0]].predictions["RCR"] = y[n:].copy()
    # Make the fault observable even in the exactly fitted limit.
    first[CHANNELS[0]].predictions["RCR"][0, 1] += 1.
    expect("polluted", lambda: compare_locks(first, first))
    return rows
