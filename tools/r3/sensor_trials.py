"""Supplementary paired trials. Fit a closed-form line to independent spatial ODE observations."""
import argparse
import cmath
import csv
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, asdict
from hashlib import sha256
from itertools import product
import math
from pathlib import Path

import numpy as np
from scipy.optimize import least_squares

from .independent import CONFIG, RU, backward, line, read, require, write, maxabs
from .metrics import csv_table

PLAN = CONFIG.with_name("sensors.json")


def sha(path):
    return sha256(path.read_bytes()).hexdigest()


def digest(a):
    return sha256(np.ascontiguousarray(a, "<f8").tobytes()).hexdigest()


@dataclass(frozen=True)
class Design:
    hz: int
    second_mmHg: float
    layout: str
    unknown_speed: bool
    extra_ms: int = 0
    separate: bool = False

    @property
    def key(self):
        return f"{self.hz}-{self.second_mmHg:g}-{self.layout}-{int(self.unknown_speed)}-{self.extra_ms}-{int(self.separate)}"

    @property
    def columns(self):
        return {"inlet": (0,), "duplicate_inlet": (0, 0), "inlet_terminal": (0, 1)}[self.layout]


def designs(cfg, study):
    base = [Design(*params) for params in product(cfg["clock"]["rates_Hz"], cfg["clock"]["second_mmHg"],
                                                 study["layout"], [False, True])]
    extra = [Design(study["stress_hz"], a, "inlet_terminal", True, d, split)
             for a, d, split in product(study["stress_second_mmHg"], study["stress_extra_terminal_ms"],
                                        [False, True]) if d or split]
    result = base+extra
    require(len(result) == len(set(result)) == len({r.key for r in result}) == 46, "sensor study size")
    return result


def noise_batches(cfg, study):
    clock = cfg["clock"]
    source = np.random.Generator(np.random.PCG64(study["seed"]))
    return {hz: source.normal(0., clock["noise_q_ml_s"], size=(clock["repeat"], 2, hz))
            for hz in clock["rates_Hz"]}


def encode(v):
    """Shift in units of 10 ms. Other parameters are logarithmic in conventional units."""
    x = np.array(v, dtype=float)
    x[[0, 1, 2, 4]] = np.log(x[[0, 1, 2, 4]])
    x[[3, 5]] /= 10
    return x


def decode(x, speed):
    rp, rd, cap = map(math.exp, x[:3])
    return rp, rd, cap, 10*x[3], math.exp(x[4]) if len(x) > 4 else speed, 10*x[5] if len(x) > 5 else 10*x[3]


class Experiment:
    def __init__(self, cfg, study, design):
        r, clock = cfg["renal"], cfg["clock"]
        self.design = design
        self.r, self.study = r, study
        self.columns = design.columns
        require(not design.separate or (design.unknown_speed and design.layout == "inlet_terminal"), "lag columns")
        self.n = 4+int(design.unknown_speed)+int(design.separate)
        self.speed, self.length = r["c_d_m_s"], r["L_m"]
        area = math.pi*r["rd_m"]**2
        self.friction = 2*math.pi*(r["zeta"]+2)*r["mu_Pa_s"]/(r["rho"]*area)
        self.Z = r["rho"]/(RU*area)
        self.pipe = self.length*self.Z*self.friction
        lag = study["base_lag_ms"]
        self.truth = np.array([r["Rp"]-self.pipe, r["Rd"], r["C"], lag, self.speed, lag+design.extra_ms])
        self.at_true = encode(self.truth)[:self.n]
        self.dc_pressure = r["pd_mmHg"]-r["pv_mmHg"]
        self.lb, self.ub = (encode(study[k])[:self.n] for k in ("lower", "upper"))
        self.starts = [encode(v)[:self.n] for v in study["initial"]]
        drive = r["pressure_drive_mmHg"]
        self.train = [(f, amp if i == 0 else design.second_mmHg, phase)
                      for i, (f, amp, phase) in enumerate(drive[:2]) if not i or design.second_mmHg]
        self.hold = drive[-1]
        require([k[0] for k in drive[:2]] == clock["fit_frequencies_Hz"] and
                self.hold[0] == clock["holdout_Hz"] and self.hold[0] not in [f for f, *_ in self.train],
                "frequency role")
        weights = np.full(1+2*len(self.train), math.sqrt(design.hz/2)/clock["noise_q_ml_s"])
        weights[0] *= math.sqrt(2.)
        self.weight = np.repeat(weights, len(self.columns))
        self.clean, self.forecast, self.physical_hash = self.exact()

    def exact(self):
        """No matrix formula. Integrate complex pressure and flow in space separately per frequency."""
        r = self.r
        rp, rd, cap, d1, speed, d2 = self.truth
        _, _, resistance = line(self.length, speed, r)
        q0 = self.dc_pressure*RU/(resistance+rp*RU+rd*RU)
        rows = [[q0]*len(self.columns)]
        physical = [complex(q0)]
        for f, amplitude, phase in (*self.train, self.hold):
            p, q = backward(self.length, speed, f, rp*RU, rd*RU, cap/RU, r)
            gain = amplitude*cmath.exp(1j*phase)/p[0]
            physical.extend(gain*p)
            physical.extend(RU*gain*q)
            z = [RU*amplitude*q[2*k]/p[0]*cmath.exp(1j*(phase-2*math.pi*f*d/1000))
                 for k, d in zip(self.columns, [d1, d2])]
            if f != self.hold[0]:
                rows.extend((np.real(z), np.imag(z)))
        return np.ravel(rows)*self.weight, np.asarray(z), digest(np.asarray(physical, dtype='<c16').view('<f8'))

    def harmonic(self, x, wave):
        """Complex flow coefficient and derivatives in the fitted coordinates at each sensor."""
        f, amp, phase = wave
        rp, rd, cap, d1, speed, d2 = decode(x, self.speed)
        s = 2j*math.pi*f
        u = 1+s*rd*cap
        load = rp+rd/u
        z = self.length*cmath.sqrt(s*(s+self.friction))/speed
        a, sinh = cmath.cosh(z), cmath.sinh(z)
        h = sinh/z
        b0 = self.Z*self.length*(s+self.friction)
        g0 = self.length*s/(self.Z*speed**2)
        g = g0*h
        denom = a*load+b0*h
        da, db, dg = -z*sinh, b0*(h-a), g0*(-h-a)
        result = []
        for i, k in enumerate(self.columns):
            force = amp*cmath.exp(1j*phase-s*(d1 if i == 0 else d2)/1000)
            num = 1 if k else g*load+a
            q = force*num/denom
            dz = -force*(a if k else 1)/denom**2
            dt = -.01*s*q
            separate = self.design.separate and i == 1
            jac = [dz*rp, dz*rd/u**2, -dz*rd*(u-1)/u**2, 0 if separate else dt]
            if self.design.unknown_speed:
                dn = 0 if k else dg*load+da
                jac.append((force*dn-q*(da*load+db))/denom)
            if self.design.separate:
                jac.append(dt if separate else 0)
            result.append((q, jac))
        return result

    def value(self, x):
        rp, rd = math.exp(x[0]), math.exp(x[1])
        total = self.pipe+rp+rd
        dc = self.dc_pressure/total
        q = np.empty(len(self.weight))
        jac = np.zeros((len(q), self.n))
        count = len(self.columns)
        q[:count] = dc
        jac[:count, :2] = [-dc*rp/total, -dc*rd/total]
        j = count
        for wave in self.train:
            for i, (z, vector) in enumerate(self.harmonic(x, wave)):
                q[j+i], q[j+i+count] = z.real, z.imag
                for col, v in enumerate(vector):
                    jac[j+i, col], jac[j+i+count, col] = v.real, v.imag
            j += 2*count
        return q*self.weight, jac*self.weight[:, None]

    def predict(self, x):
        return np.asarray([v for v, _ in self.harmonic(x, self.hold)])

    def observations(self, noise):
        """Project only the noise into the training subspace. No held-out data enter the estimates."""
        count = len(self.columns)
        data = noise[:, :count, :]
        rows = [data.mean(axis=-1)]
        spec = 2j*np.fft.rfft(data, axis=-1)/self.design.hz
        for hz, *_ in self.train:
            rows.extend((spec[:, :, hz].real, spec[:, :, hz].imag))
        return np.column_stack(rows)*self.weight+self.clean

    def check(self, cfg, bound):
        rules = self.study["diagnostics"]
        # Model mismatch on purpose in the skewed common-clock fit.
        matched = self.design.separate or self.design.extra_ms == 0
        x = self.at_true
        q, jac = self.value(x)
        forward = max(maxabs((q-self.clean)/self.weight), maxabs(self.predict(x)-self.forecast))
        if matched:
            require(forward < rules["noiseless_forward_q_ml_s"], "ODE mismatch")
        step = 1e-5
        fd = np.stack([(self.value(x+d)[0]-self.value(x-d)[0])/(2*step) for d in step*np.eye(self.n)], axis=1)
        discrepancy = max(maxabs(a-b)/maxabs(a) for a, b in zip(jac.T, fd.T))
        require(discrepancy < rules["jacobian_relative"], "sensitivity mismatch")
        s, vh = np.linalg.svd(jac, full_matrices=False)[1:]
        rank = int(np.sum(s > cfg["clock"]["svd_ratio"]*s[0]))
        local = float(10*np.linalg.norm(vh[:, 3]/s)) if rank == self.n and matched else None
        if bound is not None:
            require(rank == bound["rank"] and self.n == bound["n"], "original rank")
            if local is not None:
                require(abs(local/bound["delay_sd_ms"]-1) < rules["baseline_bound_relative"], "original SD")
        return dict(rank=rank, n=self.n, local_sd_ms=local, singular=s.tolist(), matched=matched,
                    at_truth_discrepancy_ml_s=forward, derivative_relative=discrepancy)


def verify(cfg, study, bound):
    old = {Design(**{k: row[k] for k in ("hz", "second_mmHg", "layout", "unknown_speed")}): row
           for row in bound["rows"]}
    all_cases = designs(cfg, study)
    require(len(bound["rows"]) == len(old) == 36 and set(old) == set(all_cases[:36]), "baseline design")
    return {c.key: Experiment(cfg, study, c).check(cfg, old.get(c)) for c in all_cases}


def estimate(ex, y):
    """Three fixed starts. The optimizer sees only y, weights and the training frequencies."""
    last = value = jacobian = None
    def residual(x):
        nonlocal last, value, jacobian
        last = x.copy()
        value, jacobian = ex.value(x)
        return value-y

    def jac(x):
        if last is None or not np.array_equal(x, last):
            residual(x)
        return jacobian

    tol = ex.study["tolerance"]
    choices = []
    codes = []
    for i, start in enumerate(ex.starts):
        try:
            fit = least_squares(residual, start, jac=jac, method="trf", bounds=(ex.lb, ex.ub),
                                max_nfev=ex.study["max_nfev"], gtol=tol, ftol=tol, xtol=tol)
            if np.isfinite(fit.cost) and np.isfinite(fit.x).all():
                codes.append(int(fit.status))
                if fit.success:
                    choices.append((2*float(fit.cost), i, fit.x))
            else:
                codes.append("nonfinite")
        except (ValueError, ArithmeticError, np.linalg.LinAlgError) as e:
            codes.append(type(e).__name__)
    if not choices:
        return dict(ok=False, codes=codes)
    cost, start, best = min(choices, key=lambda item: item[0])
    relative = (best-ex.lb)/(ex.ub-ex.lb)
    edge = np.minimum(relative, 1.-relative) <= ex.study["near_box_fraction"]
    estimate = list(map(float, decode(best, ex.speed)))
    # Access holdout only after fit selection. All training residuals use the specified noise weights.
    missed = np.linalg.norm(ex.predict(best)-ex.forecast)/np.linalg.norm(ex.forecast)
    return dict(ok=True, codes=codes, start=start, cost=cost, values=estimate,
                edges=np.flatnonzero(edge).tolist(), holdout_relative=float(missed))


def summary(x, reference):
    x = np.asarray(x)
    diff = x-reference
    return dict(mean=float(x.mean()), bias=float(diff.mean()), sd=float(np.std(x, ddof=1)) if len(x)>1 else None,
                rmse=float(np.sqrt(np.mean(diff*diff))), quantiles=np.quantile(x, [.025, .5, .975]).tolist())


def summarize(fits, ex):
    failures = [i for i, f in enumerate(fits) if not f["ok"]]
    touched = [i for i, f in enumerate(fits) if f["ok"] and f["edges"]]
    success = [f for f in fits if f["ok"]]
    names = ex.study["parameter_order"]
    start_failed = {str(i): f["codes"] for i, f in enumerate(fits)
                    if not all(isinstance(code, int) and code > 0 for code in f["codes"])}
    row = dict(trials=len(fits), successful=len(success), failures=failures, edge=touched,
               start_failures=start_failed, total_starts=sum(len(f["codes"]) for f in fits),
               successful_starts=sum(sum(isinstance(c, int) and c > 0 for c in f["codes"]) for f in fits))
    if success:
        m = np.array([f["values"] for f in success])
        row.update(parameters={name: summary(m[:, i], ex.truth[i]) for i, name in enumerate(names)
                               if i < ex.n},
                   edge_count={name: sum(i in f["edges"] for f in success)
                               for i, name in enumerate(names[:ex.n])},
                   holdout_q025_q50_q975=np.quantile([f["holdout_relative"] for f in success],
                                                     [.025, .5, .975]).tolist(),
                   cost_q025_q50_q975=np.quantile([f["cost"] for f in success], [.025, .5, .975]).tolist())
        if ex.design.separate:
            row["difference_ms"] = summary(m[:, 5]-m[:, 3], ex.design.extra_ms)
    return row


def trial(task):
    cfg, study, design, proof, noise, folder = task
    ex = Experiment(cfg, study, design)
    out = dict(key=design.key, **asdict(design), **proof, truth=ex.truth.tolist(), phasors_sha256=ex.physical_hash,
               observed_coefficients_sha256=digest(ex.clean), noise_sha256=digest(noise[:, :len(ex.columns)]))
    if proof["rank"] < ex.n:
        return dict(out, status="rank deficient", clean_fit=None, noisy=None)
    clean = estimate(ex, ex.clean)
    inputs = ex.observations(noise)
    fits = [estimate(ex, observation) for observation in inputs]
    archive = folder/(design.key+".json")
    write(archive, dict(key=design.key, trials=fits))
    stats = summarize(fits, ex)
    status = "complete" if clean["ok"] and not stats["failures"] else "fit failures"
    return dict(out, status=status, clean_fit=clean, noisy=stats, input_matrix_sha256=digest(inputs),
                estimates_sha256=sha(archive))


def results(rows):
    for row in rows:
        samples = row["noisy"] or {}
        param = samples.get("parameters", {})
        get = lambda k, name: param.get(k, {}).get(name)
        q = get("lag1_ms", "quantiles") or [None]*3
        yield dict(key=row["key"], hz=row["hz"], second_mmHg=row["second_mmHg"], layout=row["layout"],
                   unknown_speed=row["unknown_speed"], extra_ms=row["extra_ms"], separate=row["separate"],
                   status=row["status"], rank=row["rank"], n=row["n"], trials=samples.get("trials", 0),
                   successful=samples.get("successful", 0), edge_count=len(samples.get("edge", [])),
                   bound_ms=row["local_sd_ms"], lag1_sd_ms=get("lag1_ms", "sd"),
                   lag1_bias_ms=get("lag1_ms", "bias"), lag1_rmse_ms=get("lag1_ms", "rmse"),
                   lag1_p025_ms=q[0], lag1_median_ms=q[1], lag1_p975_ms=q[2],
                   c_bias_m_s=get("c_m_s", "bias"), c_sd_m_s=get("c_m_s", "sd"), C_bias_ml_mmHg=get("C", "bias"),
                   lag2_bias_ms=get("lag2_ms", "bias"), lag2_sd_ms=get("lag2_ms", "sd"),
                   estimated_separation_ms=samples.get("difference_ms", {}).get("mean"),
                   separation_sd_ms=samples.get("difference_ms", {}).get("sd"),
                   cost_median=samples.get("cost_q025_q50_q975", [None]*3)[1],
                   holdout_median=samples.get("holdout_q025_q50_q975", [None]*3)[1])


def checked_results(folder, independent):
    """Require the inventory, raw fit hashes, counters and published rows to agree before display."""
    cfg, study = read(CONFIG), read(PLAN)
    report = read(folder/"sensors.json")
    proof = read(folder/"precheck.json")
    records = report["rows"]
    cases = designs(cfg, study)
    require(report["inputs_sha256"] == sha(CONFIG) == study["primary_sha256"] and
            report["plan_sha256"] == sha(PLAN) and report["bounds_sha256"] == sha(independent/"speed.json")
            and report["seed"] == study["seed"] and report["repeats"] == cfg["clock"]["repeat"] and
            report["exploratory"] and report["holdout_Hz"] == cfg["clock"]["holdout_Hz"], "sensor receipt")
    require([d.key for d in cases] == [r["key"] for r in records] and len(records) == report["designs"] and
            set(proof) == {d.key for d in cases}, "sensor coverage")
    raw_count = 0
    for row, design in zip(records, cases, strict=True):
        require(all(row[k] == v for k, v in (asdict(design) | proof[design.key]).items()), "wrong sensor case")
        if row["rank"] < row["n"]:
            require(row["status"] == "rank deficient" and row["noisy"] is None and row["clean_fit"] is None,
                    "deficient fit")
            continue
        raw_count += 1
        path = folder/"individual"/(design.key+".json")
        require(sha(path) == row["estimates_sha256"], "changed trial file")
        raw = read(path)
        require(raw["key"] == design.key and len(raw["trials"]) == report["repeats"], "incomplete trials")
        ex = Experiment(cfg, study, design)
        require(ex.physical_hash == row["phasors_sha256"] and digest(ex.clean) == row["observed_coefficients_sha256"]
                and summarize(raw["trials"], ex) == row["noisy"], "changed trial summary")
    grouped = [r["noisy"] for r in records if r["noisy"]]
    require(report["trials"] == report["repeats"]*raw_count and report["deficient"] == len(records)-raw_count
            and report["failed_trials"] == sum(len(s["failures"]) for s in grouped)
            and report["failed_clean"] == sum(not r["clean_fit"]["ok"] for r in records if r["clean_fit"])
            and report["exits_at_bound"] == sum(len(s["edge"]) for s in grouped)
            and report["total_starts"] == sum(s["total_starts"] for s in grouped)
            and report["successful_starts"] == sum(s["successful_starts"] for s in grouped), "trial counts")
    table = list(results(records))
    with (folder/"sensors.csv").open(encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        require(reader.fieldnames == list(table[0]) and list(reader) == [
            {k: str(v) if v is not None else "" for k, v in x.items()} for x in table], "trial table")
    return dict(seed=study["seed"], table=table, samples=report["repeats"], total=report["trials"],
                failures=report["failed_trials"], edges=report["exits_at_bound"],
                starts=report["total_starts"], failed_starts=report["total_starts"]-report["successful_starts"],
                plan_sha256=report["plan_sha256"], csv_sha256=sha(folder/"sensors.csv"))


def run(independent, out, workers):
    out.mkdir(parents=True)
    cfg, study = read(CONFIG), read(PLAN)
    require(sha(CONFIG) == study["primary_sha256"], "different primary study")
    table = independent/"speed.json"
    all_cases = designs(cfg, study)
    proof = verify(cfg, study, read(table))
    write(out/"precheck.json", proof)
    trials = out/"individual"
    trials.mkdir()
    noise = noise_batches(cfg, study)
    tasks = [(cfg, study, d, proof[d.key], noise[d.hz], trials) for d in all_cases]
    rows = []
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for item in pool.map(trial, tasks, chunksize=1):
            rows.append(item)
            print(item["key"], item["status"], flush=True)
    for amp in cfg['clock']['second_mmHg']:
        require(len({r['phasors_sha256'] for r in rows if r['second_mmHg'] == amp}) == 1,
                'sensor design or delay changed the physical Fourier coefficients')
    grouped = [r["noisy"] for r in rows if r["noisy"]]
    report = dict(schema="healthhub.r3.sensor-trials.v1", exploratory=True, seed=study["seed"],
                  inputs_sha256=sha(CONFIG), plan_sha256=sha(PLAN), bounds_sha256=sha(table),
                  holdout_Hz=cfg["clock"]["holdout_Hz"], repeats=cfg["clock"]["repeat"], designs=len(rows),
                  deficient=len(rows)-len(grouped), trials=sum(s["trials"] for s in grouped),
                  exits_at_bound=sum(len(s["edge"]) for s in grouped),
                  failed_trials=sum(len(s["failures"]) for s in grouped),
                  failed_clean=sum(not r["clean_fit"]["ok"] for r in rows if r["clean_fit"] is not None),
                  total_starts=sum(s["total_starts"] for s in grouped),
                  successful_starts=sum(s["successful_starts"] for s in grouped),
                  noise_per_hz={str(hz): digest(v) for hz, v in noise.items()}, rows=rows)
    csv_table(out/"sensors.csv", list(results(rows)))
    write(out/"sensors.json", report)
    checked_results(out, independent)
    print({k: v for k, v in report.items() if k not in ("rows", "noise_per_hz")})


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--independent", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workers", type=int, choices=range(1, 17), default=4)
    run(**vars(ap.parse_args()))
