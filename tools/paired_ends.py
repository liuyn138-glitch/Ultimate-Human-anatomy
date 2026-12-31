"""Repeat the alpha.1 trial menu as pairs. No interpolation of recorded human judgements."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from hh.atlas import sha
from research.renal_lumen.clearance import nearest
from research.renal_lumen.cuts import read_atlas
from research.renal_lumen.intersections import relation, screen
from research.renal_lumen.pairing import MENU, Plane, endpoint, tube
from research.renal_lumen.ports import load, read, record
from research.renal_lumen.surfaces import require
from research.renal_lumen.trunks import N, SCALE, STATIONS, TARGETS, read_guides

LOCK = "44e544a342a56ef2258d036257b896156ecdd7fcdd8e458e6127b2fc0f17de38"


def prepare(folder, raw):
    require(sha(folder / "ports.json") == LOCK, "requires locked alpha.1 input")
    specs, shapes = load(folder)
    guides = read_guides()
    region = read_atlas(raw)
    planes = read(folder / "plane-tests.json")
    require(len(planes) == 112, "unexpected trial count")
    tasks = {}
    for s in specs["segments"]:
        name = s["id"]
        g = guides[name]
        mesh = region[g.fj]
        ends = []
        for i, p in enumerate(s["ports"]):
            choices = [r for r in planes if r["port_id"] == p["port_id"]]
            require([(r["mode"], r["value"]) for r in choices] == list(MENU[1:]) and
                    all(r["valid"] is True for r in choices), "different end menu")
            base = Plane.create(g.endpoints()[i], g.axis)
            trials = [endpoint(mesh, base, p["source"])]
            for r in choices:
                trials.append(endpoint(mesh, Plane.create(r["origin_mm"], r["axis"]), r))
            ends.append(trials)
        ref = shapes[name, "proxy"][:2]
        tasks[name] = s, ends, ref
    return region, tasks


def run_one(name, i, j, region, tasks, stations=STATIONS, samples=N, gaps=True):
    segment, (starts, finishes), known = tasks[name]
    mesh = region[segment["fj"]]
    first, last = starts[i], finishes[j]
    control = i == 0 and j == 0
    geo, metrics = tube(mesh, first, last, baseline=control, stations=stations, samples=samples)
    if control:
        require(abs(metrics["reference_mm3"] - segment["reference"]["signed_volume"]) < 1e-8,
                "disagreement with earlier clipping")
        if (stations, samples) == (STATIONS, N):
            require(all(np.array_equal(a, b) for a, b in zip(known, geo, strict=True)),
                    "different baseline mesh")
    # Stop on invalid geometry. Nonempty intersection reports are study results.
    self_hits = screen(*geo)
    conflicts = {}
    if not self_hits:
        for fj, q in region.items():
            test = relation(geo, (q.xyz, q.faces))
            want = "first_inside_second" if fj == mesh.fj else "separate"
            if test["state"] != want:
                conflicts[fj] = test
    eligible = not self_hits and not conflicts
    gap = None
    if eligible and gaps:
        # Measure a specified pair only. The nearest structure may have changed.
        other = segment["nearest_neighbor"]["other"]
        against = region[other]
        gap = nearest(geo, {other: (against.xyz, against.faces)})["gap_mm"]
    return dict(segment=name, inlet=i, outlet=j, separated=eligible,
                self_hits=self_hits, conflicts=conflicts, watch_gap_mm=gap, **metrics)


def begin(folder, raw):
    global REGION, TASKS
    REGION, TASKS = prepare(folder, raw)


def work(spec, stations, samples, gaps):
    return run_one(*spec, REGION, TASKS, stations, samples, gaps)


def run(args):
    require(1 <= args.workers <= 6, "worker count 1 to 6")
    require(not args.out.exists(), "choose fresh output")
    size = len(MENU)
    scenarios = [(s, i, j) for s in TARGETS for i in range(size) for j in range(size)]
    if args.subset:
        subset = read(args.subset)
        selected = {tuple(r) for r in subset}
        scenarios = [r for r in scenarios if r in selected]
        require(bool(scenarios) and len(scenarios) == len(subset), "invalid selection")
    stations, samples = {"coarse": (13, 48), "standard": (25, 96),
                         "fine": (49, 192)}[args.level]
    job = partial(work, stations=stations, samples=samples, gaps=not args.no_distance)
    with ProcessPoolExecutor(max_workers=args.workers, initializer=begin,
                             initargs=(args.input, args.raw)) as pool:
        rows = []
        for row in pool.map(job, scenarios):
            rows.append(row)
            if len(rows) % 25 == 0 or len(rows) == len(scenarios):
                print(len(rows), "of", len(scenarios), "conflicts or self-hits",
                      sum(not r["separated"] for r in rows), flush=True)
    a = read(args.input / "ports.json")
    batch = dict(schema="healthhub.paired-ends.v1", units="mm", scale=SCALE,
                 ports_sha256=LOCK, menu=list(MENU), stations=stations, samples=samples,
                 watch={s["id"]: s["nearest_neighbor"]["other"] for s in a["segments"]},
                 scope="isolated geometric trials, no measurements or connected flow", rows=rows)
    record(args.out, batch)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--input", type=Path, required=True, help="verified alpha.1 surfaces directory")
    cli.add_argument("--raw", type=Path, default=ROOT / "data/raw")
    cli.add_argument("--level", choices=("coarse", "standard", "fine"), default="standard")
    cli.add_argument("--workers", type=int, default=3)
    cli.add_argument("--no-distance", action="store_true")
    cli.add_argument("--subset", type=Path, help="list of [segment,inlet,outlet] triples")
    cli.add_argument("--out", type=Path, required=True)
    run(cli.parse_args())
