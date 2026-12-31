"""Two pressure channels on the same clock vs a single downstream pressure."""
import numpy as np

from .metrics import tone, digest, csv_table, peak


def pulse(t, lag, cfg):
    return np.exp(-((t-cfg["pulse_t0_s"]-np.asarray(lag)[..., None])/cfg["gaussian_scale_s"])**2)


def estimate(t, data, cfg):
    """Peak-bin initial guess, then scalar least squares with a known incident waveform."""
    tau = t[np.argmax(data, axis=-1)]-cfg["pulse_t0_s"]
    converged = np.zeros_like(tau, dtype=bool)
    for _ in range(24):
        fitted = pulse(t, tau, cfg)
        grad = 2*(t-cfg["pulse_t0_s"]-tau[..., None])*fitted/cfg["gaussian_scale_s"]**2
        step = np.sum((data-fitted)*grad, axis=-1)/np.sum(grad*grad, axis=-1)
        tau += step
        converged = abs(step) <= 1e-12
        if converged.all():
            break
    return tau, converged


def sensitivity(t, delays, cfg, positions):
    """Noise-scaled J with columns ln(c), clock/(10 ms)."""
    y = pulse(t, delays, cfg)
    g = 2*(t-cfg["pulse_t0_s"]-delays[:, None])*y/cfg["gaussian_scale_s"]**2
    j = np.column_stack(((-positions[:, None]*g/cfg["speed_m_s"]).ravel(), .01*g.ravel()))
    _, s, vh = np.linalg.svd(j/cfg["noise_relative"], full_matrices=False)
    rank = int(np.count_nonzero(s > s[0]*1e-10))
    sd = None
    if rank == 2:
        sd = (np.sqrt(np.sum((vh.T/s)**2, axis=1))*[cfg["speed_m_s"], 10.]).tolist()
    return dict(singular=s.tolist(), rank=rank, sd_speed_m_s_delay_ms=sd)


def summary(x, target):
    return dict(mean=float(x.mean()), sd=float(x.std(ddof=1)), bias=float(x.mean()-target),
                quantiles=np.quantile(x, [.025, .5, .975]).tolist())


def study(cfg, out):
    c = cfg["common_clock"]
    rng = np.random.Generator(np.random.PCG64(c["seed"]))
    x = np.array(c["x_m"])
    v, delta = c["speed_m_s"], c["delta_ms"]*.001
    delays = x/v+delta
    dx = x[1]-x[0]
    new_speeds = np.linspace(*c["range_m_s"], 91)
    shifts = delays[1]-x[1]/new_speeds
    rows, summary_rows, examples = [], [], []
    for hz in c["rate_Hz"]:
        t = np.arange(round(hz*c["window_s"]))/hz
        truth = pulse(t, x/v, c)
        signal = pulse(t, delays, c)
        tau, good = estimate(t, signal, c)
        if not good.all():
            raise ValueError("noiseless delay fit stalled")
        observed_speed = dx/(tau[1]-tau[0])
        bias = tau[1]-x[1]/observed_speed
        discrepancy = []
        for speed, clock in zip(new_speeds, shifts, strict=True):
            alternative = pulse(t, x/speed+clock, c)
            discrepancy.append(float(abs(alternative[1]-signal[1]).max()))
            if hz == c["rate_Hz"][-1]:
                examples.append(dict(speed_m_s=speed, shared_delta_ms=clock*1000,
                                     far_max_abs=discrepancy[-1], near_max_abs=abs(alternative[0]-signal[0]).max()))
        single = sensitivity(t, delays[1:], c, x[1:])
        double = sensitivity(t, delays, c, x)
        cross = []
        for frequency in (5, 25, 50, c["wrap_Hz"]):
            k = round(c["window_s"]*frequency)
            ratio = tone(signal[1], k)/tone(signal[0], k)
            cross.append(dict(Hz=frequency, near_amplitude=abs(tone(signal[0], k)),
                              gain=float(abs(ratio)), wrapped_deg=float(np.angle(ratio, deg=True)),
                              signed_apparent_ms=float(-np.angle(ratio)*1000/(2*np.pi*frequency)),
                              true_ms=1000*dx/v, period_ms=1000/frequency))
        noise = rng.normal(0., c["noise_relative"], size=(c["repeat"], 2, len(t)))
        trial, done = estimate(t, signal+noise, c)
        keep = done.all(axis=1) & (trial[:, 1] > trial[:, 0])
        dt = trial[keep, 1]-trial[keep, 0]
        speed = dx/dt
        offset = np.array(1000*(trial[keep, 1]-x[1]/speed))
        err_ms = float(abs(np.diff(tau)[0]-dx/v)*1000)
        summary_rows.append(dict(rate_Hz=hz, physical_sha256=digest(truth), observed_sha256=digest(signal),
                                 delays_ms=(tau*1000).tolist(), velocity_m_s=observed_speed,
                                 inferred_delta_ms=bias*1000, error_ms=err_ms,
                                 pass_clean=err_ms < c["noiseless_error_ms"], single=single, double=double,
                                 common_shift_family_max_far_error=max(discrepancy),
                                 single_if_clock_ignored_m_s=float(x[1]/tau[1]),
                                 two_with_independent_plus_5ms_far_m_s=dx/(dx/v+.005),
                                 cross_spectrum=cross, noise_sha256=digest(noise),
                                 samples=len(trial), failed=np.flatnonzero(~keep).tolist(),
                                 failure_rate=float(1-keep.mean()), speed=summary(speed, v),
                                 delta_ms=summary(offset, 1000*delta), transit_ms=summary(1000*dt, 1000*dx/v)))
        for j, time in enumerate(t):
            rows.append(dict(Hz=hz, t_s=time, measured_near=signal[0, j], measured_far=signal[1, j],
                             physical_near=truth[0, j], physical_far=truth[1, j]))
    csv_table(out/"equal-delay-family.csv", examples)
    csv_table(out/"pressure-clocks.csv", rows)
    return dict(config=c, physical_transit_ms=dx/v*1000, far_delay_ms=delays[1]*1000,
                feasible_ms=[float(shifts.min()*1000), float(shifts.max()*1000)], trials=summary_rows)
