"""A supporting-plane test for FJ3578 versus the candidate right renal vein inlet."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from research.renal_lumen.cuts import section
from research.renal_lumen.intersections import screen, relation
from research.renal_lumen.pairing import Plane, End, MENU, below_volume, tube
from research.renal_lumen.ports import record
from research.renal_lumen.rings import transport, distances
from research.renal_lumen.surfaces import require
from research.renal_lumen.trunks import SCALE
from tools.paired_ends import prepare, LOCK
from tools.paired_contacts import Surface, classify

OPTIONS = (0, *range(7, 15))
LEVELS = ((13, 48), (25, 96), (49, 192))
DELTA_MM = .001


def limit(plane, direction, other):
    """Translation along direction where the support plane reaches the most advanced vertex."""
    rate = float(plane.axis @ direction)
    require(rate > 0 and abs(np.linalg.norm(direction) - 1.) < 1e-10, "invalid advance")
    scores = plane.signed(other.xyz)
    order = np.argsort(scores)
    peak = int(order[-1])
    difference = float(scores[peak] - scores[order[-2]])
    require(difference > 1e-8, "nonunique supporting vertex")
    return float(scores[peak] / rate), peak, difference


def cap_test(xyz, point, n):
    """Point in the cap plane. Signed winding and point-to-polygon clearance."""
    rel = xyz - point
    require(np.max(abs(rel @ n)) < 1e-8, "point away from cap plane")
    v = rel @ transport(n[None])[0].T
    b = np.roll(v, -1, axis=0)
    signed = np.arctan2(v[:, 0] * b[:, 1] - v[:, 1] * b[:, 0],
                        (v * b).sum(1)).sum() / (2 * np.pi)
    gap = float(distances(np.zeros((1, 2)), v)[0])
    require(abs(signed - 1) < 1e-8 and gap > 1e-8, "support point not inside cap")
    return gap


def begin(folder, raw):
    global REGION, INDEX, ADJACENT
    REGION, INDEX = prepare(folder, raw)
    ref = REGION["FJ3578"]
    ADJACENT = Surface(ref.xyz, ref.faces)


def study(opt):
    s, (starts, finishes), _ = INDEX["RRV"]
    mesh, ref = REGION[s["fj"]], REGION["FJ3578"]
    p = starts[opt].plane
    forward = starts[0].plane.axis
    shift, k, first_gap = limit(p, forward, ref)
    require(shift < 0, "not behind original inlet")
    peak = ref.xyz[k]
    details = []
    for stations, samples in LEVELS:
        trial = dict(stations=stations, samples=samples)
        for eps in [-DELTA_MM, 0., DELTA_MM]:
            plane = Plane.create(p.origin + (shift + eps) * forward, p.axis)
            r = section(mesh, plane.origin, plane.axis)
            first = End(plane, r.area, r.xyz, below_volume(mesh, plane))
            pair, _ = tube(mesh, first, finishes[0], stations=stations, samples=samples)
            x, f = pair
            require(not screen(x, f), "local self-contact")
            if eps == 0.:
                # The construction plane has a finite precision representation.
                # At the critical value use the cap witness, never a fragile 3D sign.
                trial["cap_interior_gap_mm"] = cap_test(x[:samples], peak, plane.axis)
                trial["peak_plane_error_mm"] = float(abs(plane.signed(peak)))
                continue
            signed = float(plane.signed(peak))
            a = relation(pair, (ref.xyz, ref.faces))
            check, hits, _ = classify(Surface(x, f), ADJACENT)
            require(check == a["state"] and hits == sum(a["hits"].values()),
                    "inconsistent triangle tests")
            if eps < 0:
                require(signed > 0 and check == "intersect" and hits > 0, "expected crossing")
                trial["minus"] = dict(state=check, plane_offset_mm=signed, hits=hits)
            else:
                require(signed < 0 and check == "separate" and hits == 0, "expected gap")
                trial["plus"] = dict(state=check, plane_offset_mm=signed, hits=hits)
        details.append(trial)
    print(opt, shift, "mm", int(ref.raw_ids[k]), flush=True)
    return dict(option=opt, tilt=MENU[opt], shift_mm=shift, support_v=int(ref.raw_ids[k]),
                support_mm=peak.tolist(), normal=p.axis.tolist(),
                gap_to_second_projection_mm=first_gap, details=details)


def run(args):
    require(1 <= args.workers <= 4 and not args.out.exists(), "fresh output and 1 to 4 workers")
    with ProcessPoolExecutor(max_workers=args.workers, initializer=begin,
                             initargs=(args.input, args.raw)) as pool:
        rows = list(pool.map(study, OPTIONS))
    record(args.out, dict(schema="healthhub.rrv-support.v1", ports_sha256=LOCK,
           segment="RRV", inlet="FJ3577", neighbor="FJ3578", outlet_option=0, scale=SCALE,
           step_mm=DELTA_MM, scope="synthetic geometry, no biological tolerance", rows=rows))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--raw", type=Path, default=ROOT / "data/raw")
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--out", type=Path, required=True)
    run(parser.parse_args())
