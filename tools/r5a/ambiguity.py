"""Post hoc synthetic diagnosis of the weak inertia direction. No record I/O."""
import argparse
from pathlib import Path

import numpy as np

from hh.r5a import CFG, CONFIG_HASH, encode, require
from hh.r5a.fit import response
from hh.r5a.synthetic import example, state_solution
from .exchange import Table, UNITS, export

STUDY = "2a562ee7b39ed78ee2f910b5fa25973ca2d085a0"
S = CFG["synthetic"]
TRUTH = S["truth"][0]


def alternative(lam, truth=TRUTH):
    rp, rd, c = (truth[k] for k in ("rp", "rd", "c"))
    tau = rd*c
    require(0 < lam < tau, "admissibility requires 0 < lambda < Rd C")
    return dict(Rp=rp+lam/c, Rd=rd-lam/c, C=tau/(rd-lam/c), L=lam*rp)


def direct(omega, rp, rd, c, inertance):
    # Solve a separate pair of circuit equations at each frequency.
    vals = []
    for s in 1j*omega:
        A = np.array([[rp+inertance*s, 1.], [-1., c*s+1/rd]])
        vals.append(np.linalg.solve(A, np.array([1., 0.]))[0])
    return np.array(vals)


def parameters(R, alt):
    return np.array([np.log(alt["Rp"]/alt["Rd"]), np.log(alt["Rd"]*alt["C"]), 0.,
                     np.log((alt["Rp"]+alt["Rd"])/R), np.log(alt["L"])])


def unique(r, gain, omega):
    g = r*gain-1.
    require(omega > 0 and g.real > 0 and g.imag > 0, "degenerate phase or magnitude")
    u = g.real/(omega*g.imag)
    a = abs(g)**2/g.real
    rp = r/(1+a)
    return dict(Rp=float(rp), Rd=float(r-rp), C=float(u*r/(rp*(r-rp))))


def derivative(w, tau, u):
    s = 1j*w
    h = .01
    den = 1+s*u
    jac = np.column_stack((-np.ones_like(w), s*tau/(1.+s*tau), -s*h/den,
                           -s*h, -s*h*(1.+s*tau)/den))
    full = np.vstack([jac.real, jac.imag])
    v = np.array([0., 0., 1.-u/tau, -1., u/tau])
    singular = np.linalg.svd(full, compute_uv=False)
    err = float(np.linalg.norm(full @ v)/np.linalg.norm(v))
    return dict(rank=int((singular > singular[0]*CFG["fitting"]["svd_rtol"]).sum()),
                normalized_null_error=err, singular_values=singular.tolist(), direction=v.tolist())


def study():
    rp, rd, c = (TRUTH[k] for k in ("rp", "rd", "c"))
    R, tau = rp+rd, rd*c
    p, _, t = example("high")
    n = len(p)//2
    wk = 2*np.pi*np.arange(p.shape[1])/t
    w = 2*np.pi*np.r_[0., np.logspace(-2, 3, 1001)]
    h0 = direct(w, rp, rd, c, 0.)
    T = np.full(len(p), t)
    Y = state_solution(p, T, rp, rd, c)
    out = dict(schema="healthhub.r5a.ambiguity.v1", source_kind="synthetic",
               subject="instrument", config_sha256=CONFIG_HASH, study_commit=STUDY, exploratory=True,
               channel="column 3", transfer_points=len(w), frequencies_hz=[0, .01, 1000], test=len(p)-n,
               no_delay_one_tone=unique(R, Y[0, 1]/p[0, 1], wk[1]),
               derivative=derivative(wk, tau, tau*rp/R), lowpass=[], compensated=[])
    for hz in S["challenge"]["lowpass_hz"]:
        lam = 1/(2*np.pi*hz)
        alt = alternative(lam)
        coeff = alt["Rp"], alt["Rd"], alt["C"], alt["L"]
        observed = h0/(1+1j*w*lam)
        reconstructed = direct(w, *coeff)
        production, _ = response(parameters(R, alt), w, R)
        q = state_solution(p, T, rp, rd, c, lowpass_hz=hz)
        q_alt = p[n:]*direct(wk, *coeff)
        e = float(np.linalg.norm(q_alt[:, 1:]-q[n:, 1:])/np.linalg.norm(q[n:, 1:]))
        out["lowpass"].append(dict(frequency_hz=hz, **alt, E=e,
            max_relative_equations=float(np.max(abs(reconstructed/observed-1))),
            max_relative_estimator=float(np.max(abs(production/observed-1))),
            max_abs_DC_ml_s=float(np.max(abs(q_alt[:, 0]-q[n:, 0])))))
    previous = None
    for i in range(11):
        lam = .001/2**i
        alt = alternative(lam)
        shifted = direct(wk, alt["Rp"], alt["Rd"], alt["C"], alt["L"])*np.exp(1j*wk*lam)
        dy = (p[n:]*shifted-Y[n:])[:, 1:]
        e = float(np.linalg.norm(dy)/np.linalg.norm(Y[n:, 1:]))
        row = dict(lambda_ms=lam*1000, E=e, delay_ms=-lam*1000, **alt)
        if previous is not None:
            row["order"] = float(np.log2(previous/e))
        previous = e
        out["compensated"].append(row)
    return out


def outputs(result):
    table = Table("synthetic")
    for name in ("lowpass", "compensated"):
        for i, row in enumerate(result[name]):
            for k, v in row.items():
                table.add("instrument", name+"_"+str(i), "column 3", "inertia", k, v,
                          "mL/s" if k == "max_abs_DC_ml_s" else "ms" if k == "lambda_ms" else UNITS.get(k, "1"))
    x = result["derivative"]
    for k in ("rank", "normalized_null_error"):
        table.add("instrument", "zero_inertia", "column 3", "sensitivity", k, x[k])
    for key, v in result["no_delay_one_tone"].items():
        table.add("instrument", "one_tone_zero_delay", "column 3", "RCR", key, v, UNITS[key])
    js, csv = export(table.rows)
    return {"ambiguity.json": encode(result), "ambiguity-metrics.json": js, "ambiguity-metrics.csv": csv}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    folder = parser.parse_args().out
    folder.mkdir(parents=True, exist_ok=False)
    result = study()
    for key, raw in outputs(result).items():
        with (folder/key).open("xb") as f:
            f.write(raw)
    print("rank", result["derivative"]["rank"], "last order", result["compensated"][-1]["order"])
