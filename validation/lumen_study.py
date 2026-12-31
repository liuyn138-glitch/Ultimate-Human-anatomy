"""R4: renal artery lumen and centreline from public CT, and how repeatable they are.

    python validation/ct_fetch.py --out build/claude/ct
    python validation/lumen_study.py --ct build/claude/ct --out build/claude/r4-01

Needs NumPy, SciPy and the volumes written by ct_fetch.py.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
import zlib
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")  # one thread per worker process

try:
    import numpy as np
    from scipy import ndimage, signal
except ImportError as missing:
    if __name__ == "__main__":
        print(f"BLOCKED_TOOL: {missing.name} is not installed", file=sys.stderr)
        sys.exit(3)
    raise

from artery import MMHG, RESISTANCE
from check import FAIL, PASS, prepare_output, write_json
from dataset import InputError
from lumen import WALL_HU, WALL_MM, Blur, LumenError, Volume, cheapest_path, fit, measure, rays, refine, section, threshold

HERE = Path(__file__).resolve().parent
MANIFEST = json.loads((HERE / "data/idc_ct.json").read_text(encoding="utf-8"))
CASES = {c["patient"]: c for c in MANIFEST["cases"] if "vessels" in c}
LEAST_CONTRAST = 60.0  # HU between blood and wall
FWHM = 2 * math.sqrt(2 * math.log(2))


# --------------------------------------------------------------------------
# What the scan itself tells
# --------------------------------------------------------------------------

def blood_level(v: Volume, centre: np.ndarray) -> tuple[float, float]:
    """Brightness of the aorta within 4 mm of its centre and the noise there."""
    offsets = np.array([p for p in np.ndindex(9, 9, 9)]) - 4.0
    values = v.at(np.asarray(centre) + offsets[(offsets ** 2).sum(1) <= 16])
    middle = float(np.median(values))
    return middle, 1.4826 * float(np.median(np.abs(values - middle)))


def plane_blur(v: Volume, z: float) -> float:
    """Width of the point spread in the slice, from the edge between air and skin.

    Along the front of the body the brightness rises from -1000 HU. The distance
    between 16 % and 50 % of the step to soft tissue is one standard deviation.
    """
    found = []
    for height in np.arange(z - 45, z + 45.1, 3):
        k = int(np.clip(height / v.spacing[0], 0, len(v.data) - 1))
        s = np.asarray(v.data[k], dtype=np.float32)
        body = ndimage.binary_opening(s > -300, iterations=3)
        label, n = ndimage.label(body)
        if not n:
            continue
        body = label == np.argmax(np.bincount(label.ravel())[1:]) + 1
        columns = np.where(body.any(0))[0]
        middle = (columns[0] + columns[-1]) // 2
        half = int(60 / v.spacing[2])
        front = body.argmax(0)
        for i in range(middle - half, middle + half, 3):
            j = front[i]
            if j < 12 or j + 12 >= s.shape[0]:
                continue
            slope = np.polyfit(np.arange(-4, 5) * v.spacing[2], front[i - 4:i + 5] * v.spacing[1], 1)[0]
            normal = np.array([1, -slope]) / math.hypot(1, slope)
            r = np.arange(-5, 4, 0.1)
            line = ndimage.map_coordinates(s, [j + r * normal[0] / v.spacing[1], i + r * normal[1] / v.spacing[2]], order=1)
            if np.median(line[:20]) > -950 or np.median(line[-25:]) < -200:
                continue
            low, high = -1000.0, 0.0
            cross = [np.interp(low + q * (high - low), np.maximum.accumulate(line), r) for q in (0.1587, 0.5)]
            found.append(cross[1] - cross[0])
    if len(found) < 50:
        raise LumenError("too few clean skin edges")
    return float(np.median(found))


def scanner(v: Volume, entry: dict, z: float) -> Blur:
    """The slice sensitivity profile is taken as a Gaussian whose full width at half maximum is the slice thickness."""
    axis = math.hypot(entry["thickness_mm"] / FWHM, v.spacing[0] / math.sqrt(6))
    return Blur(plane_blur(v, z), axis)


# --------------------------------------------------------------------------
# One vessel in one phase
# --------------------------------------------------------------------------

def usable(rows: list[dict]) -> tuple[int, int]:
    """Stations of the free main stem: without the aorta, 2 mm behind the origin and 3 mm before the distal end."""
    r = np.array([row["fit"] if row["ok"] else np.nan for row in rows])
    last = len(r) - 3
    level = np.nanmedian(r[-15:-3]) if len(r) > 18 else np.nanmedian(r)
    first = last
    while first > 0 and (not np.isfinite(r[first - 1]) or r[first - 1] < 1.6 * level) and np.isfinite(r[max(0, first - 3):first]).any():
        first -= 1
    return first + 2, last


def trace(v: Volume, blur: Blur, distal: np.ndarray, aorta: np.ndarray, known: np.ndarray | None = None) -> dict:
    """Centreline and radii. known is the course found in another scan of the same person."""
    blood, noise = blood_level(v, aorta)
    if blood < WALL_HU + LEAST_CONTRAST:
        raise LumenError(f"blood is only {blood - WALL_HU:.0f} HU brighter than the wall")
    path, low = known, None
    if known is None:
        # A narrow vessel is dimmed by the blur: accept darker voxels only when the path is interrupted.
        for low in (0.45, 0.35, 0.25):
            try:
                path = cheapest_path(v, distal, aorta, blood, low=low)
                break
            except LumenError:
                if low == 0.25:
                    raise
    line, t = refine(v, path, blood, blur, noise, known is not None)
    rows = measure(v, line, t, blood, blur, noise)
    first, last = usable(rows)
    return {"blood": blood, "noise": noise, "path_level": low, "rows": rows, "first": first, "last": last}


def tangents(line: np.ndarray) -> np.ndarray:
    t = np.gradient(line, axis=0)
    return t / np.linalg.norm(t, axis=1, keepdims=True)


def shift_between(a: Volume, b: Volume, origin_a: np.ndarray, origin_b: np.ndarray, low: np.ndarray, high: np.ndarray, reach: float = 24.0, step: float = 1.2) -> tuple[np.ndarray, float]:
    """Translation from positions in a to positions in b for one box, by normalised cross-correlation."""
    base = origin_a - origin_b
    def block(v: Volume, low: np.ndarray, high: np.ndarray) -> np.ndarray:
        axes = [np.arange(p, q, step) for p, q in zip(low, high)]
        return np.clip(v.at(np.stack(np.meshgrid(*axes, indexing="ij"), axis=-1)), -150, 200).astype(float)
    small, wide = block(a, low, high), block(b, low + base - reach, high + base + reach)
    small = small - small.mean()
    ones = np.ones_like(small)
    n = small.size
    mean = signal.fftconvolve(wide, ones, "valid") / n
    power = signal.fftconvolve(wide ** 2, ones, "valid") / n - mean ** 2
    score = signal.fftconvolve(wide, small[::-1, ::-1, ::-1], "valid") / n / np.sqrt(np.maximum(power, 0.1 * small.var()) * small.var())
    best = np.unravel_index(score.argmax(), score.shape)
    return base + np.array(best) * step - reach, float(score[best])


# --------------------------------------------------------------------------
# Tubes of known radius
# --------------------------------------------------------------------------

def tube(shape: tuple[int, ...], spacing: np.ndarray, centre: np.ndarray, t: np.ndarray, radius: float, blur: Blur, fine: int = 4) -> np.ndarray:
    """Share of lumen and of lumen plus wall in every voxel after blurring, on a grid fine times finer.

    Written separately from lumen.blurred(), which it is used to test.
    """
    step = spacing / fine
    axes = [(np.arange(n * fine) - (fine - 1) / 2) * h for n, h in zip(shape, step)]
    p = np.stack(np.meshgrid(*axes, indexing="ij"), axis=-1) - centre
    square = (p ** 2).sum(-1) - (p @ t) ** 2
    out = []
    for r in (radius, radius + WALL_MM):
        inside = ndimage.gaussian_filter((square < r * r).astype(np.float32), np.array([blur.axis, blur.plane, blur.plane]) / step)
        out.append(inside.reshape(shape[0], fine, shape[1], fine, shape[2], fine).mean((1, 3, 5)))
    return np.array(out)


def estimates(v: Volume, centre: np.ndarray, t: np.ndarray, blood: float, blur: Blur, noise: float) -> list[float]:
    image = section(v, centre, t)
    f = fit(image, blood, blur.across(t), 2.5, noise)
    return [f.radius if f.ok else math.nan, rays(image, f.offset)[0], threshold(image, blood, f.offset)]


def random_direction(rng: np.random.Generator) -> np.ndarray:
    t = rng.normal(size=3)
    return t / np.linalg.norm(t)


def phantom(job: tuple[float, float]) -> dict:
    """Tubes in uniform fat with correlated noise; the blur is known up to the interpolation of the voxels."""
    blood, radius = job
    rng = np.random.default_rng(zlib.crc32(repr(job).encode()))
    spacing, shape, true = np.array([1.0, 0.8, 0.8]), (22, 26, 26), Blur(0.8, 0.8)
    seen = Blur(math.hypot(true.plane, 0.8 / math.sqrt(12), 0.8 / math.sqrt(6)), math.hypot(true.axis, 1 / math.sqrt(12), 1 / math.sqrt(6)))
    found = []
    for _ in range(12):
        t, centre = random_direction(rng), np.array(shape) * spacing / 2 + rng.uniform(-0.5, 0.5, 3)
        lumen, all_ = tube(shape, spacing, centre, t, radius, true)
        grain = ndimage.gaussian_filter(rng.normal(size=shape), (0.4, 0.8, 0.8))
        v = Volume((-100 + (WALL_HU + 100) * all_ + (blood - WALL_HU) * lumen + 20 * grain / grain.std()).astype(np.float32), spacing)
        found.append(estimates(v, centre + rng.uniform(-0.5, 0.5, 3), t, blood, seen, 20))
    found = np.array(found) - radius
    return {"blood_hu": blood, "radius_mm": radius, "accepted": int(np.isfinite(found[:, 0]).sum()), "bias_mm": np.nanmean(found, 0).tolist(), "sd_mm": np.nanstd(found, 0).tolist()}


# --------------------------------------------------------------------------
# One person: everything that needs the volumes
# --------------------------------------------------------------------------

def open_phase(folder: Path, name: str, phase: str) -> tuple[Volume, np.ndarray]:
    path = folder / f"{name}_{phase}.npy"
    return Volume.load(path), np.array(json.loads(path.with_suffix(".json").read_text(encoding="utf-8"))["origin_mm"])[::-1]


def matched(a: dict, b: dict, shift: np.ndarray | float = 0.0, reach: float = 2.0) -> np.ndarray:
    """Pairs of radii (fit, rays, threshold for a and b) at the same place along the vessel.

    The remaining offset between the two courses is removed first; it is a
    movement of the organ, not an error of the radius.
    """
    ra, rb = ([row for row in x["rows"][x["first"]:x["last"]] if row["ok"]] for x in (a, b))
    if len(ra) < 4 or len(rb) < 4:
        return np.empty((0, 7))
    pa, pb = np.array([r["position"] for r in ra]) + shift, np.array([r["position"] for r in rb])
    for _ in range(10):
        d = np.linalg.norm(pa[:, None] - pb[None], axis=2)
        pair = d.argmin(1)
        pa = pa + np.median(pb[pair] - pa, axis=0)
    d = np.linalg.norm(pa[:, None] - pb[None], axis=2)
    pair = d.argmin(1)
    return np.array([[ra[i]["s"]] + [ra[i][k] for k in ("fit", "rays", "threshold")] + [rb[j][k] for k in ("fit", "rays", "threshold")]
                     for i, j in enumerate(pair) if d[i, j] < reach]).reshape(-1, 7)


def fat_sites(v: Volume, level: float, count: int) -> list[np.ndarray]:
    """Centres of the most uniform pieces of fat near a level, at least 20 mm apart."""
    k0, k1 = max(0, int((level - 40) / v.spacing[0])), min(len(v.data), int((level + 40) / v.spacing[0]))
    skip = np.maximum(1, np.rint(2 / v.spacing)).astype(int)
    part = np.asarray(v.data[k0:k1:skip[0], ::skip[1], ::skip[2]], dtype=np.float32)
    size = np.maximum(3, np.rint(16 / (skip * v.spacing))).astype(int)
    mean = ndimage.uniform_filter(part, size)
    spread = ndimage.uniform_filter(part ** 2, size) - mean ** 2
    spread[(mean < -125) | (mean > -80)] = np.inf
    edge = np.ceil(14 / (skip * v.spacing)).astype(int)  # the tube needs 11 mm on every side
    border = np.ones(part.shape, bool)
    border[tuple(slice(e, -e) for e in edge)] = False
    spread[border] = np.inf
    sites: list[np.ndarray] = []
    for flat in np.argsort(spread, axis=None):
        where = np.array(np.unravel_index(flat, part.shape))
        if not np.isfinite(spread[tuple(where)]):
            break
        place = (where * skip + [k0, 0, 0]) * v.spacing
        if all(np.linalg.norm(place - s) > 20 for s in sites):
            sites.append(place)
            if len(sites) == count:
                break
    return sites


def inserted(v: Volume, blur: Blur, blood: float, noise: float, level: float, rng: np.random.Generator) -> list[dict]:
    """Tubes added to real fat of this scan, so that noise and texture are real."""
    rows = []
    # The estimated blur contains the interpolation of the voxels; the tube is made with the part before sampling.
    before = Blur(*(math.sqrt(max(0.09, b ** 2 - h ** 2 / 4)) for b, h in ((blur.plane, v.spacing[1]), (blur.axis, v.spacing[0]))))
    for number, place in enumerate(fat_sites(v, level, 6)):
        corner = np.rint(place / v.spacing).astype(int) - np.ceil(11 / v.spacing).astype(int)
        shape = tuple(2 * np.ceil(11 / v.spacing).astype(int) + 1)
        piece = np.asarray(v.data[tuple(slice(c, c + n) for c, n in zip(corner, shape))], dtype=np.float32)
        fat = float(np.median(piece))
        radius = (1.5, 2.5, 3.5)[number % 3]
        t, centre = random_direction(rng), (np.array(shape) - 1) / 2 * v.spacing + rng.uniform(-0.5, 0.5, 3)
        lumen, all_ = tube(shape, v.spacing, centre, t, radius, before, 3)
        made = Volume((piece + (WALL_HU - fat) * all_ + (blood - WALL_HU) * lumen).astype(np.float32), v.spacing)
        start = centre + rng.uniform(-0.5, 0.5, 3)
        rows.append({"radius_mm": radius, "estimates_mm": estimates(made, start, t, blood, blur, noise),
                     "blur_minus_20": estimates(made, start, t, blood, Blur(0.8 * blur.plane, 0.8 * blur.axis), noise)[0],
                     "blur_plus_20": estimates(made, start, t, blood, Blur(1.2 * blur.plane, 1.2 * blur.axis), noise)[0]})
    return rows


def liver_side(v: Volume) -> float:
    """Where the largest solid organ lies: distance of its centre from the middle of the body in mm, positive to the left."""
    skip = np.maximum(1, np.rint(4 / v.spacing)).astype(int)
    part = ndimage.gaussian_filter(np.asarray(v.data[::skip[0], ::skip[1], ::skip[2]], dtype=np.float32), 1)
    solid = ndimage.binary_opening((part > 20) & (part < 220), iterations=5)
    label, n = ndimage.label(solid)
    if not n:
        return math.nan
    organ = np.argwhere(label == np.argmax(np.bincount(label.ravel())[1:]) + 1)
    body = np.where((part > -300).any((0, 1)))[0]
    return float((organ[:, 2].mean() - (body[0] + body[-1]) / 2) * skip[2] * v.spacing[2])


def blur_at(folder: Path, name: str, z: float) -> tuple[Blur, str]:
    (v, origin), (w, origin_w) = open_phase(folder, name, "arterial"), open_phase(folder, name, "later")
    try:
        return scanner(v, CASES[name]["arterial"], z), "arterial"
    except LumenError:  # same reconstruction kernel in both phases
        return scanner(w, CASES[name]["later"], z + (origin - origin_w)[0]), "later"


def surroundings(job: tuple[Path, str]) -> dict:
    """What does not depend on a single vessel: the side of the liver and the inserted tubes."""
    folder, name = job
    v, _ = open_phase(folder, name, "arterial")
    middle = np.mean([s["aorta"] for s in CASES[name]["vessels"].values()], axis=0)
    blood, noise = blood_level(v, next(iter(CASES[name]["vessels"].values()))["aorta"])
    rng = np.random.default_rng(zlib.crc32(name.encode()))
    return {"case": name, "liver_mm": liver_side(v), "inserted": inserted(v, blur_at(folder, name, middle[0])[0], blood, noise, middle[0], rng)}


def vessel(job: tuple[Path, str, str]) -> dict:
    """All measurements of one vessel."""
    folder, name, title = job
    case, rng = CASES[name], np.random.default_rng(zlib.crc32((name + title).encode()))
    (v, origin), (w, origin_w) = open_phase(folder, name, "arterial"), open_phase(folder, name, "later")
    seed = case["vessels"][title]
    distal, aorta = np.array(seed["distal"]), np.array(seed["aorta"])
    blur, source = blur_at(folder, name, aorta[0])
    main = trace(v, blur, distal, aorta)
    row = {"vessel": title, "blur_mm": [blur.plane, blur.axis], "blur_from": source, "main": main}

    # Seeds as another operator might place them, and other assumptions about blur.
    again = []
    for _ in range(5):
        try:
            other = trace(v, blur, distal + rng.normal(0, 1.5, 3), aorta + rng.normal(0, 2, 3))
            again.append(matched(main, other)[:, [0, 1, 4]].tolist())
        except LumenError as error:
            again.append(str(error))
    row["seeds"] = again
    line = np.array([r["position"] for r in main["rows"]])
    # The same sections with other assumptions: mean change of the radius in mm.
    middle = slice(main["first"], main["last"])
    stations, t = line[middle], tangents(line)[middle]
    before = np.array([r["fit"] for r in main["rows"][middle]])
    row["assumptions"] = {}
    for label, factor, wall in (("blur -20 %", 0.8, (WALL_HU, WALL_MM)), ("blur +20 %", 1.2, (WALL_HU, WALL_MM)), ("wall 0.5 mm", 1.0, (WALL_HU, 0.5)), ("wall 1.5 mm", 1.0, (WALL_HU, 1.5)),
                                ("wall 20 HU", 1.0, (20.0, WALL_MM)), ("wall 60 HU", 1.0, (60.0, WALL_MM)), ("unchanged", 1.0, (WALL_HU, WALL_MM))):
        after = np.array([r["fit"] if r["ok"] else np.nan for r in measure(v, stations, t, main["blood"], Blur(factor * blur.plane, factor * blur.axis), main["noise"], wall)])
        row["assumptions"][label] = float(np.nanmean(after - before))

    # Every second slice: two images with half the data and mostly independent noise.
    halves = []
    for start in (0, 1):
        half = Volume(v.data[start::2], v.spacing * [2, 1, 1])
        coarse = Blur(blur.plane, math.hypot(case["arterial"]["thickness_mm"] / FWHM, half.spacing[0] / math.sqrt(6)))
        offset = np.array([start * v.spacing[0], 0, 0])
        try:
            one = trace(half, coarse, distal - offset, aorta - offset)
            for r in one["rows"]:
                r["position"] = (np.array(r["position"]) + offset).tolist()
            halves.append(one)
        except LumenError as error:
            halves.append(str(error))
    row["halves"] = matched(*halves).tolist() if all(isinstance(h, dict) for h in halves) else [str(h) for h in halves if isinstance(h, str)]

    # The later contrast phase: another breath-hold, another heart beat, weaker contrast.
    first = max(0, main["first"] - 2)
    shift, score = shift_between(v, w, origin, origin_w, line.min(0) - 15, line.max(0) + 15)
    try:
        try:
            blur_w = scanner(w, case["later"], aorta[0] + shift[0])
        except LumenError:
            blur_w = Blur(blur.plane, math.hypot(case["later"]["thickness_mm"] / FWHM, w.spacing[0] / math.sqrt(6)))
        later = trace(w, blur_w, distal + shift, aorta + shift, line[first:] + shift)
        row["later"] = {"blood": later["blood"], "noise": later["noise"], "similarity": score, "pairs": matched(main, later, shift, 3.0).tolist()}
    except LumenError as error:
        row["later"] = str(error)
    for r in main["rows"]:
        r.update({k: round(r[k], 4) for k in ("fit", "ratio", "residual", "rays", "share", "threshold")}, position=[round(x, 3) for x in r["position"]])
    return row


# --------------------------------------------------------------------------
# Summary
# --------------------------------------------------------------------------

def result(name: str, question: str, rule: str, status: str, **data: object) -> dict:
    return {"id": name, "question": question, "rule": rule, "status": status, **data}


def verdict(ok: bool) -> str:
    return PASS if ok else FAIL


def spread(d: np.ndarray) -> dict:
    d = np.asarray(d, float)
    return {"count": int(len(d)), "mean_mm": float(d.mean()), "sd_mm": float(d.std(ddof=1)), "p95_absolute_mm": float(np.percentile(np.abs(d), 95)), "largest_mm": float(np.abs(d).max())}


def geometry(rows: list[dict], key: str = "fit", mu: float = 4e-3, rho: float = 1060.0) -> dict:
    """Length, radii and the lumped resistance and inertance of the measured stretch."""
    r = np.array([row[key] for row in rows if row["ok"] and np.isfinite(row[key])]) * 1e-3
    length = len(rows) * 1e-3
    return {"length_mm": 1e3 * length, "mean_radius_mm": 1e3 * float(r.mean()), "smallest_radius_mm": 1e3 * float(r.min()),
            "resistance_mmHg_s_ml": float(length * np.mean(8 * mu / (math.pi * r ** 4)) / RESISTANCE), "inertance_mmHg_s2_ml": float(length * np.mean(rho / (math.pi * r ** 2)) / RESISTANCE),
            "resistance_from_mean_radius": float(length * 8 * mu / (math.pi * r.mean() ** 4) / RESISTANCE)}


def summarise(tubes: list[dict], people: list[dict]) -> list[dict]:
    vessels = [(p["case"], v) for p in people for v in p["vessels"]]
    out = []
    large = [t for t in tubes if t["radius_mm"] >= 1.5]
    out.append(result("R4-1", "已知半径的合成血管能否测准", "半径不小于 1.5 mm 时，拟合法的平均偏差小于 0.1 mm，且全部被接受",
                      verdict(all(abs(t["bias_mm"][0]) < 0.1 and t["accepted"] == 12 for t in large)), table=tubes))

    real = [r for p in people for r in p["inserted"]]
    error = np.array([np.array(r["estimates_mm"], float) - r["radius_mm"] for r in real])
    blur = np.array([[r["blur_minus_20"] - r["radius_mm"], r["blur_plus_20"] - r["radius_mm"]] for r in real])
    good = np.isfinite(error[:, 0])
    out.append(result("R4-2", "把合成血管放进真实图像后能否测准", "误差的均值小于 0.1 mm，95% 的绝对误差小于 0.25 mm",
                      verdict(good.mean() > 0.95 and abs(error[good, 0].mean()) < 0.1 and np.percentile(np.abs(error[good, 0]), 95) < 0.25),
                      tubes=len(real), accepted=int(good.sum()), fit=spread(error[good, 0]), rays=spread(error[np.isfinite(error[:, 1]), 1]), threshold=spread(error[np.isfinite(error[:, 2]), 2]),
                      fit_if_blur_20_percent_smaller=spread(blur[np.isfinite(blur[:, 0]), 0]), fit_if_blur_20_percent_larger=spread(blur[np.isfinite(blur[:, 1]), 1])))

    tries = [q for _, v in vessels for q in v["seeds"]]
    lost = [q for q in tries if isinstance(q, str) or not q]
    seeds = np.concatenate([np.array(q)[:, 2] - np.array(q)[:, 1] for q in tries if not isinstance(q, str) and q])
    out.append(result("R4-3", "换一组种子点，结果是否相同", "同一位置半径之差的标准差小于 0.1 mm，失败次数不超过 5%", verdict(seeds.std() < 0.1 and len(lost) <= 0.05 * len(tries)),
                      repeats=len(tries), failed=len(lost), difference=spread(seeds)))

    halves = [(c, v["vessel"], np.array(v["halves"])) for c, v in vessels if v["halves"] and not isinstance(v["halves"][0], str)]
    d = np.concatenate([h[:, 4:] - h[:, 1:4] for *_, h in halves])
    out.append(result("R4-4", "用奇数层与偶数层各测一次，结果是否相同", "均值之差小于 0.05 mm，标准差小于 0.2 mm", verdict(abs(np.nanmean(d[:, 0])) < 0.05 and np.nanstd(d[:, 0]) < 0.2 and len(halves) == len(vessels)),
                      vessels=len(halves), fit=spread(d[np.isfinite(d[:, 0]), 0]), rays=spread(d[np.isfinite(d[:, 1]), 1]), threshold=spread(d[np.isfinite(d[:, 2]), 2])))

    later, reasons = [], {}
    for c, v in vessels:
        x = v["later"]
        if isinstance(x, dict) and x["pairs"]:
            pairs = np.array(x["pairs"])
            later.append({"case": c, "vessel": v["vessel"], "contrast_hu": x["blood"] - WALL_HU, "stations": len(pairs), "arterial_mm": float(pairs[:, 1].mean()), "later_mm": float(pairs[:, 4].mean()), "sd_mm": float((pairs[:, 4] - pairs[:, 1]).std())})
        else:
            reasons[f"{c} {v['vessel']}"] = x if isinstance(x, str) else "fewer than four accepted sections"
    gap = np.array([x["later_mm"] - x["arterial_mm"] for x in later])
    percent = 100 * gap / np.array([x["arterial_mm"] for x in later])
    out.append(result("R4-5", "同一人在较晚增强期再测一次", "只报告，不设阈值：两期的对比度、呼吸位置与心动相位都不同", "REPORTED", vessels=later, not_measurable=reasons,
                      mean_radius_difference=spread(gap), percent={"mean": float(percent.mean()), "sd": float(percent.std(ddof=1))}))

    rows = []
    for c, v in vessels:
        part = [r for r in v["main"]["rows"][v["main"]["first"]:v["main"]["last"]]]
        ok = [r for r in part if r["ok"]]
        rows.append({"case": c, "vessel": v["vessel"], "blood_hu": v["main"]["blood"], "noise_hu": v["main"]["noise"], "blur_mm": v["blur_mm"], "blur_from": v["blur_from"], "accepted": len(ok) / len(part), **geometry(part),
                     "rays_minus_fit_mm": float(np.nanmean([r["rays"] - r["fit"] for r in ok])), "threshold_minus_fit_mm": float(np.nanmean([r["threshold"] - r["fit"] for r in ok])),
                     "resistance_with_rays": geometry(part, "rays")["resistance_mmHg_s_ml"], "resistance_with_threshold": geometry(part, "threshold")["resistance_mmHg_s_ml"],
                     "path_level": v["main"]["path_level"], "assumptions_mm": v["assumptions"]})
    out.append(result("R4-6", "常用的半高边缘法与固定阈值法差多少", "符号与合成血管一致：半高边缘法偏大，固定阈值法偏小（按血管取平均）",
                      verdict(np.mean([r["rays_minus_fit_mm"] for r in rows]) > 0 > np.mean([r["threshold_minus_fit_mm"] for r in rows])),
                      rays_minus_fit=spread([r["rays_minus_fit_mm"] for r in rows]), threshold_minus_fit=spread([r["threshold_minus_fit_mm"] for r in rows])))

    labels = list(vessels[0][1]["assumptions"])
    sensitivity = {k: {"mean_mm": float(np.mean([v["assumptions"][k] for _, v in vessels])), "largest_mm": float(np.max(np.abs([v["assumptions"][k] for _, v in vessels])))} for k in labels}
    out.append(result("R4-7", "结果对假设有多敏感", "模糊量改变 20%、管壁厚度改变 0.5 mm 或亮度改变 20 HU 时，按血管平均的半径变化都小于 0.2 mm", verdict(all(x["largest_mm"] < 0.2 for x in sensitivity.values())), change=sensitivity))

    share = [r["resistance_mmHg_s_ml"] / 12 for r in rows]
    out.append(result("R4-8", "测得的几何给出多大的阻力与惯性", "每条血管至少 90% 的截面被接受；沿程积分的阻力不小于用平均半径算得的阻力", verdict(all(r["accepted"] >= 0.9 and r["resistance_mmHg_s_ml"] >= r["resistance_from_mean_radius"] * (1 - 1e-9) for r in rows)),
                      vessels=rows, share_of_bed_resistance_percent=[100 * min(share), 100 * float(np.median(share)), 100 * max(share)]))

    sides = []
    for p in people:
        seeds_ = CASES[p["case"]]["vessels"]
        sides.append({"case": p["case"], "liver_mm": p["liver_mm"], "vessels": {k: s["distal"][2] - s["aorta"][2] for k, s in seeds_.items()}})
    ok = all(s["liver_mm"] < 0 and all((x < 0) == k.startswith("right") for k, x in s["vessels"].items()) for s in sides)
    out.append(result("R4-9", "左右是否一致", "按 DICOM 坐标，右侧血管在主动脉右方，左侧在左方；最大的实质器官（肝）的中心在身体右侧", verdict(ok), sides=sides, human_review="PENDING"))
    return out


def figure(rows: list[dict]) -> str:
    by = {r["id"]: r for r in rows}
    blue, orange, green = "#257de0", "#f47230", "#1a8f6a"
    out = ['<text x="16" y="24" class="t">已知半径的血管：三种量法差多少</text>', '<text x="16" y="42" class="s">测得半径减真实半径 (mm)。合成血管，血液 300 HU，竖线为标准差</text>']
    fx, fy = (lambda r: 40 + 300 * (r - 0.5) / 4), (lambda e: 190 - 150 * e)
    for y in (-0.8, -0.4, 0, 0.4, 0.8):
        out.append(f'<line x1="56" x2="356" y1="{fy(y):.1f}" y2="{fy(y):.1f}" class="{"z" if y == 0 else "g"}"/><text x="48" y="{fy(y) + 4:.1f}" text-anchor="end" class="k">{y:+.1f}</text>'.replace("+0.0", "0"))
    table = [t for t in by["R4-1"]["table"] if t["blood_hu"] == 300]
    for k, (color, name, up) in enumerate(((blue, "拟合（本方法）", 0), (orange, "半高边缘", 0), (green, "固定阈值", 0))):
        points = [(fx(t["radius_mm"]) + 16, fy(t["bias_mm"][k]), 150 * t["sd_mm"][k]) for t in table if t["bias_mm"][k] is not None and math.isfinite(t["bias_mm"][k])]
        out.append(f'<polyline fill="none" stroke="{color}" stroke-width="2" points="' + " ".join(f"{x:.1f},{y:.1f}" for x, y, _ in points) + '"/>')
        out += [f'<line x1="{x:.1f}" x2="{x:.1f}" y1="{y - s:.1f}" y2="{y + s:.1f}" stroke="{color}" stroke-width="1.5"/><circle cx="{x:.1f}" cy="{y:.1f}" r="4" fill="{color}" stroke="#fff" stroke-width="1.5"/>' for x, y, s in points]
        out.append(f'<text x="364" y="{points[-1][1] + up + 4:.1f}" class="l">{name}</text>')
    out += [f'<text x="{fx(r) + 16:.1f}" y="332" text-anchor="middle" class="k">{r}</text>' for r in (1, 2, 3, 4)] + ['<text x="206" y="352" text-anchor="middle" class="s">真实半径 (mm)</text>']
    sensitive = by["R4-7"]["change"]
    bars = [("奇偶层，图像噪声", by["R4-4"]["fit"]["sd_mm"]), ("换种子点", by["R4-3"]["difference"]["sd_mm"]),
            ("模糊量差 20%", max(abs(sensitive[k]["mean_mm"]) for k in ("blur -20 %", "blur +20 %"))), ("管壁厚度差 0.5 mm", max(abs(sensitive[k]["mean_mm"]) for k in ("wall 0.5 mm", "wall 1.5 mm"))),
            ("管壁亮度差 20 HU", max(abs(sensitive[k]["mean_mm"]) for k in ("wall 20 HU", "wall 60 HU"))), ("另一增强期", by["R4-5"]["mean_radius_difference"]["sd_mm"])]
    out += ['<text x="500" y="24" class="t">同一条血管再测一次，半径差多少</text>', '<text x="500" y="42" class="s">mm。前两项与最后一项为标准差，中间三项为平均变化</text>']
    for k, (name, size) in enumerate(bars):
        y = 66 + 42 * k
        width = 200 * size / 0.3
        out.append(f'<text x="640" y="{y + 15}" text-anchor="end" class="l">{name}</text><path d="M648 {y}h{width - 4:.1f}a4 4 0 0 1 4 4v14a4 4 0 0 1 -4 4h-{width - 4:.1f}z" fill="{blue}"/><text x="{656 + width:.1f}" y="{y + 15}" class="l">{size:.2f}</text>')
    out.append(f'<line x1="648" x2="648" y1="58" y2="{66 + 42 * len(bars) - 12}" class="z"/>')
    return "\n".join(['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 920 372" width="920" height="372" role="img" aria-label="三种半径量法的误差，以及重复测量的差别">',
                      '<style>text{font-family:"PingFang SC","Microsoft YaHei","Noto Sans CJK SC","WenQuanYi Zen Hei",sans-serif;fill:#16252b}.t{font-size:15px;font-weight:600}.s,.k{font-size:12px;fill:#526269}.l{font-size:12.5px}.g{stroke:#e4e9ea}.z{stroke:#8b989d}</style>',
                      '<rect width="920" height="372" fill="#fff"/>', *out, "</svg>"]) + "\n"


def render(data: dict) -> str:
    lines = ["# R4 实验结果", "", f"算法部分结论：**{'通过' if data['verdict'] == PASS else '未通过'}**。人工核对：**待完成**。", "", "| 编号 | 问题 | 判据 | 结果 |", "|---|---|---|---|"]
    return "\n".join(lines + [f"| {r['id']} | {r['question']} | {r['rule']} | {r['status']} |" for r in data["experiments"]]) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--ct", type=Path, required=True, help="folder written by ct_fetch.py")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=min(4, os.cpu_count() or 1))
    args = parser.parse_args(argv)
    missing = [f"{c}_{phase}" for c in CASES for phase in ("arterial", "later") if not (args.ct / f"{c}_{phase}.json").is_file()]
    if missing:
        print(f"BLOCKED_ASSET: {len(missing)} volumes are missing, run ct_fetch.py", file=sys.stderr)
        return 3
    try:
        prepare_output(args.out)
    except InputError as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2
    with ProcessPoolExecutor(args.workers) as pool:
        jobs = [(args.ct, c, t) for c in CASES for t in CASES[c]["vessels"]]
        measured = pool.map(vessel, jobs)
        around = pool.map(surroundings, [(args.ct, c) for c in CASES])
        tubes = list(pool.map(phantom, [(b, r) for b in (300, 180, 120) for r in (1.0, 1.5, 2.0, 2.5, 3.0, 4.0)]))
        measured = list(measured)
        people = [{**a, "vessels": [m for (_, c, _), m in zip(jobs, measured) if c == a["case"]]} for a in around]
    write_json(args.out / "people.json", people)
    # The courses and radii alone, for crosscheck_vmtk.py and lumen_review.py.
    short = [{"case": p["case"], "vessels": [{"vessel": v["vessel"], "main": v["main"]} for v in p["vessels"]]} for p in people]
    (args.out / "courses.json").write_text("[\n" + ",\n".join(json.dumps(p, separators=(",", ":")) for p in short) + "\n]\n", encoding="utf-8")
    rows = summarise(tubes, people)
    data = {"schema": "healthhub.claude.lumen.v1", "synthetic": False, "source": MANIFEST["source"], "verdict": verdict(all(r["status"] != FAIL for r in rows)), "human_review": "PENDING", "experiments": rows}
    write_json(args.out / "r4.json", data)
    (args.out / "r4.svg").write_text(figure(rows), encoding="utf-8")
    (args.out / "r4.md").write_text(render(data), encoding="utf-8")
    for r in rows:
        print(f"{r['status']} {r['id']}")
    print(data["verdict"])
    return 0 if data["verdict"] == PASS else 1


if __name__ == "__main__":
    sys.exit(main())
