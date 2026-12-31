"""Offline, opt-in audit on an isolated, pinned and reviewed merged checkout.

Run from R5A with --checkout pointing to a *separate* clean worktree at the base.
No executing a PR version by branch name. Uses the frozen local R3 study exports.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

import numpy as np

BASE = "17032bc505f6c038b93f0eb26a30e89f5bce9eb8"
PINS = {
    "spec.py": "84a2191b5f79dc1a9a8e61c5628edd2f37e7e2ca3ee9082ae775389ab76c22de",
    "artery.py": "82e84b338e1fe73669aeb78ef87ab25b3fb4f985995b353c899b11bbb60e93cc",
    "boileau.py": "0ebbfdd5cd112f1f5cd018572a1ba6ca9c9f39b6d0ab8389748e382a1b0358bd",
    "data/boileau2015.json": "6a4927e565eb2dec1ae19716a97ab4858887bbff52c3f2e910a763d182b7f673",
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def check_base(checkout):
    def git(*args):
        return subprocess.check_output(["git", "-C", str(checkout), *args], text=True).strip()
    require(checkout.resolve() != Path(__file__).resolve().parents[2], "need isolated checkout")
    require(git("rev-parse", "HEAD") == BASE and not git("status", "--porcelain"), "not the clean base")
    folder = checkout / "validation"
    for file, pin in PINS.items():
        require(sha256((folder/file).read_bytes()).hexdigest() == pin, "unreviewed " + file)
    sys.path.insert(0, str(folder.resolve()))
    import boileau
    for key in ("boileau", "artery", "spec"):
        require(Path(sys.modules[key].__file__).resolve() == (folder/(key + ".py")).resolve(), key)
    return boileau


def compute(base, data):
    from hh.pulse.boileau import tables, inflow
    from hh.pulse.physics import protocol
    b = check_base(base)
    example = protocol()["carotid"]
    case = json.loads(b.STORE.read_bytes())["cases"]["carotid"]
    table = tables(data, 2)
    ref = table["3D"][:, 1:]
    t = table["3D"][:, 0]
    np.testing.assert_array_equal(ref, np.column_stack([case["reference"][k] for k in b.QUANTITIES]))
    v, bed = b.vessel(case)
    # Use exactly the R3 reference radius. Keep the author's rounded area on record.
    tube = b.Artery.from_wall(v.length, example["rd_m"], case["parameters"]["thickness_m"],
                              case["parameters"]["modulus_pa"], p_ref=v.p_ref, rho=v.rho,
                              mu=v.mu, zeta=v.zeta, alpha=1.)
    names = ["L_m", "h_m", "E_Pa", "pd_Pa", "rho", "mu_Pa_s", "zeta", "Rp_SI", "Rd_SI", "C_SI", "pv_Pa"]
    np.testing.assert_array_equal([tube.length, case["parameters"]["thickness_m"],
        case["parameters"]["modulus_pa"], tube.p_ref, tube.rho, tube.mu, tube.zeta, bed.r1,
        bed.r2, bed.c, bed.p_out], [example[k] for k in names])
    rec = base/"reports/codex/r3/results"
    job, = [j for j in json.loads((rec/"manifest.json").read_bytes())["jobs"] if j["name"] == "B-400-t1"]
    cycles, cells, n = job["cycles"], job["cells"], job["steps_per_window"]
    period = case["period_s"]
    require((cycles, cells, n, period) == (9, 400, 57143, 1.1), "different setup")
    res = dict(schema="healthhub.r5a.matched-benchmark.v1", base=BASE, source_sha256=PINS,
               cloud_area_as_published_m2=v.area, harmonized_area_m2=tube.area, cells=cells,
               steps_per_cycle=n, cycle=cycles, period_s=period, initial_pressure_flow_pc=[0, 0, 0],
               rows=len(t), units=["kPa", "mL/s", "mm", "kPa"], normalization=["point", "peak", "peak", "peak"],
               inflow_terms=len(table["inflow"]), offsets={})
    for offset in (55, 56):
        source = rec/("B-vs-published.csv" if offset == 55 else "B-exploratory.csv")
        saved = np.loadtxt(source, delimiter=",", skiprows=1)
        np.testing.assert_allclose(t, saved[:, 0], rtol=0., atol=1e-12)
        local = saved[:, 2::3] if offset == 55 else saved[:, 1:]
        if offset == 55:
            np.testing.assert_array_equal(saved[:, 1::3], ref)
        # Independent 26-term cloud formula and the zero-pressure start, no output shifts.
        drive = lambda sec: b.inflow(case, sec + offset/1000.)
        original = inflow(dict(example, add_s=offset/1000.), table["inflow"])
        gap = float(max(abs(drive(s)-original(s)) for s in t))
        require(gap < 1e-16, "different inflows")
        raw = b.solve(tube, bed, cells=cells, dt=period/n, steps=cycles*n, flow=drive,
                      start=(tube.area_at(0.), 0., 0.))
        grid = (cycles-1)*period+t
        require(raw.time[0] < grid.min() and grid.max() < raw.time[-1], "incomplete window")
        cloud = np.column_stack([np.interp(grid, raw.time, wave) for wave in
            (raw.p_mid/1000., raw.q_mid*1e6, 1000.*(np.sqrt(raw.a_mid/np.pi)-example["rd_m"]),
             (raw.p_in-raw.p_out)/1000.)])
        require(np.isfinite(cloud).all(), "nonfinite result")
        norms = ref.copy()
        norms[:, 1:] = ref[:, 1:].max(axis=0)
        def rms(a):
            return np.sqrt(np.mean(a*a, axis=0))
        err = b.errors(dict(zip(b.QUANTITIES, cloud.T)), case["reference"])
        np.testing.assert_allclose([err[k]["rms"] for k in b.QUANTITIES], 100*rms((cloud-ref)/norms))
        flow = raw.dt * (raw.q_in - raw.q_bed)
        prefix = raw.volume[1:]-raw.volume[0]-np.cumsum(flow)
        result = dict(primary=offset == 55, input_max_abs_m3_s=gap, max_cfl=float(raw.largest_courant),
                      nine_cycle_prefix_over_abs_inlet=float(abs(prefix).max()/(raw.dt*abs(raw.q_in).sum())),
                      source_csv_sha256=sha256(source.read_bytes()).hexdigest(),
                      local_rms_pct=(100*rms((local-ref)/norms)).tolist(),
                      matched_cloud_rms_pct=(100*rms((cloud-ref)/norms)).tolist(),
                      rms_abs_between=rms(local-cloud).tolist(),
                      max_abs_between=abs(local-cloud).max(axis=0).tolist())
        res["offsets"][str(offset)] = result
        print(offset, result, flush=True)
    return res


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("checkout", "data", "out"):
        parser.add_argument("--"+name, type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("choose a new file")
    x = compute(args.checkout, args.data)
    with args.out.open("x", encoding="utf-8", newline="\n") as out:
        json.dump(x, out, indent=2, sort_keys=True, allow_nan=False)
        out.write("\n")


if __name__ == "__main__":
    main()
