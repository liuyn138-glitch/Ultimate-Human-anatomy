"""Identifiability in linear 0D/1D observations. The terminal impedance is never fit to the holdout."""
from dataclasses import replace
import math

import numpy as np
from scipy.optimize import least_squares

from hh.pulse.physics import ML, MMHG, tube_from, Load, protocol, require
from hh.pulse.reference import transfer, phasor, z_load
from .metrics import digest, csv_table, tone

R_UNIT = MMHG/ML
LABELS = ("Rp", "Rd", "C", "delta_ms")


def unpack(v):
    return np.r_[np.exp(v[:3]), v[3]*10 if len(v) == 4 else 0.]


def information(j, cfg):
    _, s, vh = np.linalg.svd(j, full_matrices=True)
    rank = int((s > cfg["svd_ratio"]*s[0]).sum())
    if rank == j.shape[1]:
        sd = np.sqrt(np.sum((vh.T/s)**2, axis=1))
        delay_sd = float(sd[3]*cfg["delay_scale_ms"])
    else:
        sd, delay_sd = None, None
    return dict(rank=rank, columns=j.shape[1], singular_values=s.tolist(),
                null_rows=vh[rank:].tolist(), local_sd=sd.tolist() if sd is not None else None,
                delay_sd_ms=delay_sd,
                useful_delay_precision=delay_sd is not None and delay_sd <= cfg["max_sd_ms"])


class Observation:
    """Flow coefficients at inlet of a frozen linear system. Known pressure. RCR in lab units."""
    def __init__(self, cfg, model, hz, amplitude, delay_ms):
        r, c = cfg["renal"], cfg["clock"]
        require(model in ("0D", "1D") and hz in c["rates_Hz"] and amplitude in c["second_mmHg"],
                "outside registered design")
        require(delay_ms in c["delays_ms"] and c["delay_scale_ms"] == 10, "unknown clock contract")
        self.model = model
        self.hz = hz
        self.cfg = c
        self.tube = tube_from(r) if model == "1D" else None
        self.rpipe = self.tube.resistance/R_UNIT if self.tube else 0.
        self.v = np.r_[np.log([r["Rp"]-self.rpipe, r["Rd"], r["C"]]), delay_ms/10]
        self.pressure = r["pd_mmHg"]-r["pv_mmHg"]
        self.dc_q = r["mean_q_ml_s"]
        self.lag = delay_ms
        self.t = np.arange(hz)/hz
        self.tones = [(1, r["pressure_drive_mmHg"][0][1], 0.)]
        if amplitude:
            self.tones.append((2, amplitude, 0.))
        self.holdout = tuple(r["pressure_drive_mmHg"][-1])
        require(self.holdout[0] == c["holdout_Hz"] and self.holdout[0] not in c["fit_frequencies_Hz"],
                "holdout leakage")
        self.matrix = [self._matrix(k) for k, _, _ in self.tones]
        self.sd = c["noise_q_ml_s"]*np.sqrt(np.array([1.]+[2., 2.]*len(self.tones))/hz)
        self.pressure0 = r["pv_mmHg"]
        self.source = r
        self.truth = self.physical()
        self.truth.flags.writeable = False

    def _matrix(self, k):
        if self.tube is None:
            return 1., 0., 0.
        a, b, g = transfer(self.tube, 2j*math.pi*k, self.tube.length)
        return a, b/R_UNIT, g*R_UNIT

    def physical(self):
        """True synchronous traces at x/L = 0, .5, 1. Static pressure offset plus linear waves."""
        r = self.source
        values = np.zeros((self.hz, 3, 2))
        load = Load.lab_units(*np.exp(self.v[:3]).tolist(), self.pressure0)
        for j in range(3):
            values[:, j, 0] = r["pd_mmHg"]-self.dc_q*self.rpipe*j/2
            values[:, j, 1] = self.dc_q
            for k, amp, phase in self.tones:
                z = 2j*math.pi*k
                if self.tube:
                    p, q = phasor(self.tube, load, z, self.tube.length*j/2, given="p")
                else:
                    p, q = 1., 1/z_load(z, load.rp, load.rd, load.cap)
                incident = amp*np.exp(z*self.t+1j*phase)
                values[:, j, 0] += np.imag(p*incident)
                values[:, j, 1] += np.imag(q*R_UNIT*incident)
        return values

    def observe(self, delay_ms):
        """Shift *only* the recorded flow using its exact band-limited Fourier interpolant."""
        before = digest(self.truth)
        data = self.truth.copy()
        f = np.fft.rfftfreq(self.hz, 1/self.hz)
        coeff = np.fft.rfft(self.truth[:, :, 1], axis=0)
        data[:, :, 1] = np.fft.irfft(coeff*np.exp(-2j*np.pi*f[:, None]*delay_ms*.001),
                                     n=self.hz, axis=0)
        require(before == digest(self.truth), "clock mutated physics")
        return data

    def reduce(self, q):
        return np.array([np.mean(q)]+[x for k, _, _ in self.tones
                                       for x in (tone(q, k).real, tone(q, k).imag)])

    def prediction(self, v):
        rp, rd, cap, lag = unpack(v)
        total = rp+rd+self.rpipe
        dc = self.pressure/total
        rows = [dc]
        jac = [[-dc*rp/total, -dc*rd/total, 0., 0.]]
        for (k, amp, phase), (a, b, g) in zip(self.tones, self.matrix, strict=True):
            s = 2j*math.pi*k
            u = 1+s*rd*cap
            z = rp+rd/u
            drive = amp*np.exp(1j*phase-s*lag*.001)
            q = drive*(g*z+a)/(a*z+b)
            # d(Q/P)/dZ = -det(M)/(a Z + b)^2, det M = 1.
            deriv = -drive/(a*z+b)**2
            row = np.array([deriv*rp, deriv*rd/u**2, -deriv*rd*(u-1)/u**2, -s*.010*q])
            rows.extend((q.real, q.imag))
            jac.extend((row.real, row.imag))
        return np.array(rows), np.array(jac)[:, :len(v)]

    def recover(self, coefficients, trial_ms):
        """Exact inverse of DC and the fundamental conditional on one clock hypothesis."""
        dc, re, im = coefficients[:3]
        a, b, g = self.matrix[0]
        admittance = (re+1j*im)/self.tones[0][1]*np.exp(2j*np.pi*trial_ms/1000)
        z = (a-b*admittance)/(a*admittance-g)
        total = self.pressure/dc-self.rpipe
        inv = 1/(total-z)
        rd = 1/inv.real
        cap = -inv.real**2/(2*np.pi*inv.imag)
        theta = np.array([total-rd, rd, cap])
        require(np.isfinite(theta).all() and theta.min() > 0, "no passive solution")
        return np.r_[np.log(theta), trial_ms/10]

    def forecast(self, v):
        """Apply, without refitting, the excluded 7 Hz tone to the instrument model."""
        k, amp, phase = self.holdout
        a, b, g = self._matrix(k)
        rp, rd, cap, delay = unpack(v)
        s = 2j*np.pi*k
        z = z_load(s, rp, rd, cap)
        return amp*np.exp(1j*phase-s*delay*.001)*(g*z+a)/(a*z+b)

    def optimize(self, y, lag=None):
        if lag is None and len(self.tones) == 1:
            raise ValueError("single frequency with unknown clock is underdetermined")
        try:
            start = self.recover(y, lag if lag is not None else 0.)
        except (ValueError, ArithmeticError):
            return None, "nonpassive", None
        if lag is not None and len(self.tones) == 1:
            return start, "conditional", float(np.sum(((self.prediction(start)[0]-y)/self.sd)**2))
        fixed = lag is not None

        def full(x):
            return np.r_[x, lag/10] if fixed else x

        def fun(x):
            return (self.prediction(full(x))[0]-y)/self.sd

        def grad(x):
            return self.prediction(full(x))[1][:, :len(x)]/self.sd[:, None]

        x0 = start[:3] if fixed else start
        # Broad positivity via logs. Only the clock has a finite design range.
        lo, hi = np.full(len(x0), -np.inf), np.full(len(x0), np.inf)
        if not fixed:
            lo[3], hi[3] = np.array(self.cfg["range_ms"])/10
        with np.errstate(over="raise", divide="raise", invalid="raise"):
            try:
                result = least_squares(fun, x0, jac=grad, bounds=(lo, hi), method="trf",
                                       xtol=1e-11, ftol=1e-11, gtol=1e-11, max_nfev=100)
            except (FloatingPointError, ArithmeticError, ValueError):
                return None, "invalid_iteration", None
        if not result.success or not np.isfinite(result.x).all():
            return None, "failed", None
        edge = not fixed and min(result.x[3]-lo[3], hi[3]-result.x[3]) < 1e-6
        return full(result.x), "edge" if edge else "converged", float(2*result.cost)


def forecast_record(obs, v):
    return float(abs(obs.forecast(v)/obs.forecast(obs.v)-1))


def profile(obs, clean):
    """Pointwise likelihood profile, no selection of a preferred time calibration."""
    lo, hi = obs.cfg["range_ms"]
    grid, interval = [], []
    for lag in np.linspace(lo, hi, 121):
        v, status, cost = obs.optimize(clean, lag)
        if v is None:
            grid.append([float(lag), status, None, None])
        else:
            grid.append([float(lag), status, cost, forecast_record(obs, v)])
            if cost <= 3.841458820694124:
                interval.append(unpack(v))
    if not interval:
        raise ValueError("empty profile")
    return dict(points=grid, low=np.min(interval, 0).tolist(), high=np.max(interval, 0).tolist())


def repeat(obs, clean, y, lag):
    theta, errors, cost, problems, edges = [], [], [], [], []
    h0 = obs.forecast(obs.v)
    for i, sample in enumerate(y):
        v, status, value = obs.optimize(sample, lag)
        if v is None:
            problems.append([i, status])
            continue
        if status == "edge":
            edges.append(i)
        theta.append(unpack(v))
        errors.append(abs(obs.forecast(v)/h0-1))
        cost.append(value)
    if not theta:
        return dict(failed=problems, n=len(y), failure_rate=1.)
    x = np.array(theta)
    v, status, score = obs.optimize(clean, lag)
    return dict(n=len(y), failed=problems, failure_rate=len(problems)/len(y), boundary_trials=edges,
                boundary_rate=len(edges)/len(y), noise_free=dict(estimate=unpack(v).tolist(),
                status=status, score=score, holdout_relative=forecast_record(obs, v)),
                median=np.median(x, axis=0).tolist(), sd=x.std(axis=0, ddof=1).tolist(),
                interval95=np.quantile(x, [.025, .975], axis=0).tolist(),
                median_score=float(np.median(cost)), holdout_relative_q025_q50_q975=np.quantile(
                    errors, [.025, .50, .975]).tolist())

def observation_study(cfg, out):
    c = cfg["clock"]
    rng = np.random.Generator(np.random.PCG64(c["seed"]))
    rows, full, profiles, hashes, traces = [], [], {}, {}, []
    for model in ("0D", "1D"):
        for rate in c["rates_Hz"]:
            for amp in c["second_mmHg"]:
                for lag in c["delays_ms"]:
                    name = f"{model}-{rate}-{amp}-{lag}"
                    obs = Observation(cfg, model, rate, amp, lag)
                    observed = obs.observe(lag)
                    truth = digest(obs.truth)
                    key = (model, rate, amp)
                    require(hashes.setdefault(key, truth) == truth, "changed physical trajectory")
                    clean = obs.reduce(observed[:, 0, 1])
                    predicted, jac = obs.prediction(obs.v)
                    clean_error = float(abs(clean-predicted).max())
                    require(clean_error < 1e-10, "frequency/time inconsistency")
                    info = information(jac/obs.sd[:, None], c)
                    prof = profile(obs, clean)
                    profiles[name] = prof.pop("points")
                    if rate == 240 and amp == 4:
                        for i, t in enumerate(obs.t):
                            row = dict(model=model, lag_ms=lag, t_s=t)
                            for j, station in enumerate(("in", "mid", "out")):
                                row[station+"_p_mmHg"] = obs.truth[i, j, 0]
                                row[station+"_q_mL_s"] = obs.truth[i, j, 1]
                                row[station+"_observed_q_mL_s"] = observed[i, j, 1]
                            traces.append(row)
                    noise = rng.normal(0., c["noise_q_ml_s"], size=(c["repeat"], rate))
                    samples = np.array([obs.reduce(x) for x in noise+observed[:, 0, 1]])
                    fixed = repeat(obs, clean, samples, 0.)
                    free = repeat(obs, clean, samples, None) if amp else None
                    full.append(dict(key=name, model=model, rate_Hz=rate, delay_ms=lag, second_mmHg=amp,
                                     parameter_units=LABELS, truth=unpack(obs.v).tolist(), truth_sha256=truth,
                                     observed_sha256=digest(observed), noise_sha256=digest(noise),
                                     exact_measurement_error=clean_error, coefficients=clean.tolist(),
                                     expected_sd=obs.sd.tolist(), information=info, profile=prof,
                                     assumed_sync=fixed, estimate_lag=free))
                    rows.append(dict(name=name, model=model, rate_Hz=rate, delay_ms=lag, second_mmHg=amp,
                                     rank=info["rank"], delay_sd_bound_ms=info["delay_sd_ms"],
                                     local_sd_under_budget=info["useful_delay_precision"],
                                     fixed_noiseless_C_pct=100*(fixed["noise_free"]["estimate"][2]/.12-1),
                                     fixed_clean_score=fixed["noise_free"]["score"],
                                     fixed_holdout_relative=fixed["noise_free"]["holdout_relative"],
                                     free_status="local" if free else "rank deficient",
                                     free_median_delay_ms=free["median"][3] if free else None,
                                     free_sd_delay_ms=free["sd"][3] if free else None,
                                     free_p025_ms=free["interval95"][0][3] if free else None,
                                     free_p975_ms=free["interval95"][1][3] if free else None,
                                     free_edge_fraction=free["boundary_rate"] if free else None,
                                     free_failure_rate=free["failure_rate"] if free else None,
                                     free_holdout_relative_p50=free["holdout_relative_q025_q50_q975"][1]
                                     if free else None))
                    print(name, info["rank"], info["delay_sd_ms"], flush=True)
    csv_table(out/"timing.csv", rows)
    csv_table(out/"true-vs-observed.csv", traces)
    return dict(rng="NumPy PCG64", seed=c["seed"], distribution="iid Gaussian in time, Q only",
                repeats=c["repeat"], n_datasets=c["repeat"]*len(rows), holdout_Hz=c["holdout_Hz"],
                all_time_offsets_isolated=len(hashes)*len(c["delays_ms"]) == len(rows),
                series=full), profiles


def main():
    import argparse
    from pathlib import Path
    from hh.pulse.cases import write
    from tools.clock_offset import study
    p = argparse.ArgumentParser()
    p.add_argument("--out", type=Path, required=True)
    out = p.parse_args().out
    out.mkdir(parents=True)
    cfg = protocol()
    original = study()
    row, = [r for r in original["noise_free"] if r["true_delay_ms"] == 5]
    o = cfg["clock"]
    require(abs(row["single_tone_zero_delay_bias_percent"][2]-o["old_target_bias_percent"])
            <= o["old_abs_tolerance_pp"] and row["single_tone_impedance_residual"] < o["old_fit_residual"],
            "historical clock result changed")
    write(out/"old-clock.json", original)
    record, profiles = observation_study(cfg, out)
    write(out/"timing.json", record)
    write(out/"profiles.json", profiles)


if __name__ == "__main__":
    main()
