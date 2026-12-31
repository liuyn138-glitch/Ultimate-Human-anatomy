"""Post-protocol cross-check. Uses no production, transfer matrix or analysis imports."""
import argparse
import csv
from functools import lru_cache
from hashlib import sha256
from itertools import product
import json
from pathlib import Path

import numpy as np
from scipy.integrate import solve_ivp

CONFIG = Path(__file__).resolve().parents[2]/"examples/r3/study.json"
PA = 133.322387415
RU = PA * 1e6  # 1 mmHg s/mL in SI


def require(test, what):
    if not test:
        raise ValueError(what)


def maxabs(v):
    return float(np.max(np.abs(v)))


def read(path):
    return json.loads(path.read_bytes())


def write(path, obj):
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(obj, stream, indent=2, sort_keys=True, allow_nan=False)
        stream.write("\n")


def totals(y, increments, scale, tol):
    """A check in storage space. Form the three prefix sums separately before combining."""
    require(scale > 0 and np.isfinite(scale), "normalization")
    jump = np.diff(y) - increments
    prefix = (y[1:]-y[0]) - increments.cumsum()
    final = y[-1]-y[0] - increments.sum()
    data = dict(step=maxabs(jump)/scale, prefix=maxabs(prefix)/scale, final=abs(float(final))/scale)
    for key, limit in zip(("step", "prefix", "final"),
                          ("step_relative", "prefix_relative", "volume_relative"), strict=True):
        require(data[key] <= tol[limit], "conservation "+key)
    return data


def balances(t, receipt, cap, pv, dt, tol):
    require(receipt.shape == (len(t)-1, 4) and t.shape[1] == 9 and
            np.isfinite(t).all() and np.isfinite(receipt).all() and
            np.all(receipt[:, 3] >= abs(receipt[:, 0])*(1-1e-14)), "incomplete flux ledger")
    v, b = t[:, 7], (t[:, 6]-pv)*cap
    scale = receipt[:, 3].sum()
    stages = {}
    for name, stored, i, j in (("tube", v, 0, 1), ("rcr", b, 1, 2), ("total", v+b, 0, 2)):
        increments = receipt[:, i]-receipt[:, j]
        row = totals(stored, increments, scale, tol)
        # Check with separately accumulated flows. Sensitive to sign and cancellation issues.
        delta = stored[1:]-stored[0] + np.cumsum(receipt[:, j])-np.cumsum(receipt[:, i])
        row["separate_prefix"] = maxabs(delta)/float(scale)
        require(row["separate_prefix"] <= tol["prefix_relative"], "separate flux prefixes")
        stages[name] = row
    physical = t[:, 1]-t[:, 8]
    qint = (physical[1:]+physical[:-1])*(dt*.5)
    sampled = v+b
    independent = sampled[1:]-sampled[0]-np.cumsum(qint)
    return dict(rk=stages, scale_m3=float(scale),
                native_trapezoid_prefix_relative=maxabs(independent)/float(scale),
                native_trapezoid_final_relative=float(independent[-1]/scale))


def constants(tube):
    rho = tube["density"]
    r = tube["radius"]
    speed = np.sqrt(2*tube["modulus"]*tube["thickness"]/(3*r*rho))
    area = np.pi*r*r
    return rho, r, speed, area


def radius_pressure(area, tube):
    rho, r, c, _ = constants(tube)
    return (np.sqrt(area/np.pi)-r)*(2*rho*c**2/r) + (tube["pe"]+tube["pd"])


def terminal(t, tube, load, tol):
    rho, r, c, area = constants(tube)
    flux = t[:, 5]
    z = load["kind"]
    pc = t[:, 6]
    p = radius_pressure(t[:, 4], tube)
    q0 = area*c
    if z == "absorb":
        mismatch = (flux/t[:, 4]-4*c*((t[:, 4]/area)**.25-1))/c
        power = None
    else:
        sink = pc if z == "rcr" else load["pv"]
        mismatch = (p-sink-load["rp"]*flux)/(rho*c*c)
        power = (p*flux - sink*flux - load["rp"]*flux**2)/(rho*c*c*q0)
        require(maxabs(power) <= tol["bc_scaled_abs"], "interface work")
    target = (pc-load["pv"])/load["rd"] if z == "rcr" else flux
    require(maxabs(mismatch) <= tol["bc_scaled_abs"] and
            maxabs(target-t[:, 8])/q0 <= tol["bc_scaled_abs"], "interface or distal sign")
    return dict(bc=maxabs(mismatch), work=maxabs(power) if power is not None else None,
                distal=maxabs(target-t[:, 8])/q0)


def audit_window(job, raw, cfg):
    name = job["name"]
    tube, load = job["tube"], job["load"]
    steps, n = job["steps_per_window"], job["cells"]
    path = raw/name
    rec = read(path/"record.json")
    require(rec["key"] == name and rec["status"] == "computed" and rec["tube"] == tube and
            rec["load"] == load and rec["cells"] == n, "case mismatch")
    with np.load(path/"trace.npz", allow_pickle=False) as a:
        t, receipt, y, frames = [a[k] for k in ("trace", "receipts", "state", "frames")]
        dt = float(a["dt_s"])
        indices = a["indices"]
        require(t.shape == (steps+1, 9) and dt == job["dt_s"] and dt > 0 and
                y.shape == (2, n) and frames.shape == (len(indices), 2, n) and
                np.all(np.diff(indices) > 0) and np.all((indices >= 0) & (indices <= steps))
                and t[-1, 6] == float(a["pc_Pa"]), "dimensions or endpoint")
    for key, arr in (("fields", t), ("state", y), ("frames", frames), ("receipts", receipt)):
        actual = sha256(arr.astype("<f8", copy=False).tobytes()).hexdigest()
        require(np.isfinite(arr).all() and actual == job[key+"_sha256"], "array "+key)
    require(np.all(t[:, :6:2] > 0) and np.all(y[0] > 0) and np.all(frames[:, 0] > 0), "negative area")
    sampled = np.r_[indices, steps]
    cells = np.concatenate((frames[:, 0], y[0][None]))
    discrepancy = maxabs(t[sampled, 7]/(tube["length"]*cells.mean(axis=1))-1)
    require(discrepancy < 1e-12, "integrated cell volume")
    summary = dict(id=name, samples=len(t), n_volumes=len(np.unique(sampled)), volume_error=discrepancy,
                   boundary=terminal(t, tube, load, cfg["solver"]),
                   balance=balances(t, receipt, load["cap"], load["pv"], dt, cfg["solver"]))
    if job["scenario"].startswith("C-small"):
        summary["spectral"] = harmonics(job, t, cfg["renal"])
    return summary


def line(length, speed, renal):
    area = np.pi*renal["rd_m"]**2
    zc = renal["rho"]*speed/area
    a = 2*np.pi*(renal["zeta"]+2)*renal["mu_Pa_s"]/(renal["rho"]*area)
    return zc, a, a*zc*length/speed


def backward(length, speed, f, rp, rd, cap, renal):
    """Return pressure and flow at inlet, middle and terminal, normalized by Q(L)=1."""
    s = 2j*np.pi*f
    zc, a, _ = line(length, speed, renal)

    def field(_, w):
        return (-length/speed)*np.array([(s+a)*w[1], s*w[0]])

    end = np.array([(rp+1/(1/rd + cap*s))/zc, 1], dtype=complex)
    solution = solve_ivp(field, (1., 0.), end, method="DOP853", t_eval=[1., .5, 0.],
                         rtol=2e-13, atol=2e-15)
    require(solution.success and np.isfinite(solution.y).all(), "DOP853 failed")
    p, q = solution.y[:, ::-1]
    return p*zc, q


def harmonics(job, t, r):
    load, tube = job["load"], job["tube"]
    length, speed = tube["length"], constants(tube)[2]
    alpha = r["small_signal_multiplier"]*(.1 if job["scenario"] == "C-smaller" else 1.)
    time = np.arange(len(t)-1)*job["dt_s"]
    fields = t[:-1, :6].copy()
    fields[:, ::2] = radius_pressure(fields[:, ::2], tube)
    fields -= fields.mean(axis=0)
    records = []
    for f, amp, phase in r["pressure_drive_mmHg"]:
        p, q = backward(length, speed, f, load["rp"], load["rd"], load["cap"], r)
        drive = alpha*amp*PA*np.exp(1j*phase)
        target = np.column_stack((p, q)).ravel()*drive/p[0]
        # Rectangle rule on the half-open uniform period, sine phasor convention.
        measure = 2j*(np.exp(-2j*np.pi*f*time) @ fields)/len(time)
        ratio = measure/target
        records.append(dict(hz=f, max_gain_error=maxabs(abs(ratio)-1),
                            max_phase_deg=maxabs(np.angle(ratio, deg=True))))
    if job["cells"] == 400:
        require(all(row["max_gain_error"] < r["small_gain_error"] and
                    row["max_phase_deg"] < r["small_phase_deg"] for row in records), "small signal")
    return records

def decisions(path, cfg):
    d, r = cfg["decision"], cfg["renal"]
    grid = set(product(d["lengths_mm"], d["Rp"], d["frequencies_Hz"], d["fraction_x"],
                       ("p", "q"), d["delay_uncertainty_ms"]))
    speed = r["c_d_m_s"]

    @lru_cache(None)
    def solve(length, rp, f):
        _, _, resistance = line(length, speed, r)
        rd, cap = r["Rd"]*RU, r["C"]/RU
        rp1 = rp*RU-resistance
        p, q = backward(length, speed, f, rp1, rd, cap, r)
        return p/q[0], q/q[0], rp*RU+rd/(1+2j*np.pi*f*rd*cap), rp1/RU

    errors = []
    with path.open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            ell, rp, f, x, delay = (float(row[k]) for k in
                                    ("L_mm", "rp_old", "f_Hz", "x_over_L", "lag_bound_ms"))
            field = row["output"]
            entry = (ell, rp, f, x, field, delay)
            require(entry in grid, "duplicate or extra decision")
            grid.remove(entry)
            p, q, rcr, rp1 = solve(ell*.001, rp, f)
            h1, h0 = (p[int(2*x)], rcr) if field == "p" else (q[int(2*x)], 1.)
            ratio = h0/h1
            phase = float(np.angle(ratio, deg=True))
            angle = 360*f*delay*.001
            error = max(abs(float(row["gain_ratio_0D_over_1D"])/abs(ratio)-1),
                        abs(float(row["absolute_gain_1D_SI"])/abs(h1)-1),
                        abs(float(row["absolute_gain_0D_SI"])/abs(h0)-1))
            phi_error = abs(float(row["phase_0D_minus_1D_deg"])-phase)
            require(error < 1e-8 and phi_error < 1e-6 and abs(float(row["rp_matched"])-rp1) < 1e-12 and
                    abs(float(row["phase_uncertainty_deg"])-angle) < 1e-12, "decision coefficient")
            low = max(0, abs(phase)-angle)
            high = min(180, abs(phase)+angle)
            label = "1D"
            if abs(abs(ratio)-1) <= d["gain_relative"] and low <= d["phase_deg"]:
                label = "0D" if high <= d["phase_deg"] else "ambiguous"
            require(label == row["decision"], "decision class")
            errors.append([error, phi_error])
    require(not grid, "missing decisions")
    return dict(consistent=len(errors), ode_solves=solve.cache_info().currsize,
                max_relative_gain_error=float(np.max(np.array(errors)[:, 0])),
                max_phase_error_deg=float(np.max(np.array(errors)[:, 1])))


def measure_design(cfg):
    r, clock = cfg["renal"], cfg["clock"]
    length = r["L_m"]
    speed = r["c_d_m_s"]
    _, _, resistance = line(length, speed, r)
    center = np.log([r["Rp"]-resistance/RU, r["Rd"], r["C"], speed])
    base = np.r_[center[:3], .5, center[3]]
    frequencies = clock["fit_frequencies_Hz"]
    require(frequencies == [1, 2] and clock["holdout_Hz"] not in frequencies and
            clock["delay_scale_ms"] == 10, "holdout or time contract")

    def measured(v):
        rp, rd, cap = np.exp(v[:3])*[RU, RU, 1/RU]
        delta, c = .010*v[3], np.exp(v[4])
        dc = (r["pd_mmHg"]-r["pv_mmHg"])*RU/(resistance+rp+rd)
        rows = [[dc, dc]]
        for f in frequencies:
            p, q = backward(length, c, f, rp, rd, cap, r)
            h = RU*q[[0, 2]]*np.exp(-2j*np.pi*f*delta)/p[0]
            rows.extend([h.real, h.imag])
        return np.array(rows)

    def jac(h):
        columns = []
        for shift in h*np.eye(5):
            columns.append((measured(base+shift)-measured(base-shift))/(2*h))
        return np.stack(columns, axis=-1)

    coarse, J = jac(1e-4), jac(5e-5)
    result = []
    layouts = {"inlet": [0], "duplicate_inlet": [0, 0], "inlet_terminal": [0, 1]}
    for rate, amp, loc, free in product(clock["rates_Hz"], clock["second_mmHg"], layouts, [False, True]):
        n = 5 if free else 4
        m = 5 if amp else 3
        k = r["pressure_drive_mmHg"][0][1]
        weight = (np.array([np.sqrt(2), k, k, amp, amp])[:m]*
                  np.sqrt(rate/2)/clock["noise_q_ml_s"])
        matrix = (J[:m, layouts[loc], :n]*weight[:, None, None]).reshape(-1, n)
        _, s, vh = np.linalg.svd(matrix, full_matrices=True)
        rank = int(np.count_nonzero(s > s[0]*clock["svd_ratio"]))
        delay = speed_sd = None
        if rank == n:
            delay = float(10*np.linalg.norm(vh[:, 3]/s))
            if free:
                speed_sd = float(speed*np.linalg.norm(vh[:, 4]/s))
        result.append(dict(hz=rate, second_mmHg=amp, layout=loc, unknown_speed=free,
                           rank=rank, n=n, singular=s.tolist(), delay_sd_ms=delay,
                           speed_sd_m_s=speed_sd, precision=delay is not None and delay <= clock["max_sd_ms"]))
    return dict(method="frozen linear pipe, noise per sample, unknowns log Rp Rd C, delay/10 ms, optional log c",
                delay_ms=5., relative_jacobian_difference=maxabs(coarse-J)/maxabs(J),
                columns_relative=[maxabs(coarse[:, :, j]-J[:, :, j])/maxabs(J[:, :, j]) for j in range(5)],
                rows=result)


def run(raw, waves, out):
    out.mkdir(parents=True)
    cfg = read(CONFIG)
    manifest = read(waves/"manifest.json")
    inputs = read(raw/"inputs.json")
    require(inputs == manifest["run_inputs"] and not inputs["blocked"]
            and sha256(CONFIG.read_bytes()).hexdigest() == inputs["configuration"], "input manifest")
    expected = {f"{name}-{n}-t{div}" for name, n, div in inputs["jobs"]}
    require(len(manifest["jobs"]) == len(expected) == 40 and
            expected == {row["name"] for row in manifest["jobs"]}, "job coverage")
    diagnostics = [audit_window(job, raw, cfg) for job in manifest["jobs"]]
    proof = decisions(waves/"decision.csv", cfg)
    all_rk = [s for q in diagnostics for s in q["balance"]["rk"].values()]
    crosscheck = dict(schema="healthhub.r3.ode.v1", inputs_sha256=sha256(CONFIG.read_bytes()).hexdigest(),
                      scope="last stored window per job, RK receipts, not a replay of hidden stages",
                      decisions=proof, jobs=diagnostics, samples=sum(row["samples"] for row in diagnostics),
                      volumes=sum(row["n_volumes"] for row in diagnostics),
                      max_bc=max(row["boundary"]["bc"] for row in diagnostics),
                      max_volume_error=max(row["volume_error"] for row in diagnostics),
                      max_rk={k: max(abs(r[k]) for r in all_rk) for k in all_rk[0]},
                      max_trapezoid_prefix=max(row["balance"]["native_trapezoid_prefix_relative"]
                                               for row in diagnostics))
    write(out/"independent.json", crosscheck)
    design = measure_design(cfg)
    write(out/"speed.json", design)
    print("PASS", crosscheck["samples"], "states,", proof["consistent"], "decisions",
          "exploratory designs", len(design["rows"]))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    for name in ("raw", "waves", "out"):
        ap.add_argument("--"+name, type=Path, required=True)
    run(**vars(ap.parse_args()))
