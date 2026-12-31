"""Download the public CT series listed in data/idc_ct.json and store them as volumes.

    python validation/ct_fetch.py --out build/claude/ct [--case C3N-00380]

The images come from the NCI Imaging Data Commons over HTTPS, without an account.
Every object is checked against the MD5 that the archive states, every header must
declare that the patient's identity was removed, and the slices must form one
regular axial volume. Written per series: NAME.npy (int16 Hounsfield units, axes
z, y, x) and NAME.json. No header text about the patient is kept. The volumes stay
in the ignored build directory. Needs NumPy and pydicom.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from xml.etree import ElementTree

import numpy as np

HERE = Path(__file__).resolve().parent
MANIFEST = HERE / "data/idc_ct.json"
BUCKET = "https://idc-open-data.s3.amazonaws.com/"
SPACE = "{http://s3.amazonaws.com/doc/2006-03-01/}"


def get(url: str, tries: int = 5) -> bytes:
    for attempt in range(tries):
        try:
            with urllib.request.urlopen(url, timeout=60) as answer:
                return answer.read()
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            if attempt == tries - 1:
                raise
            time.sleep(2 ** attempt)
    raise AssertionError


def listing(prefix: str) -> list[tuple[str, str]]:
    """(key, MD5) of every object of a series."""
    found, token = [], None
    while True:
        query = {"list-type": "2", "prefix": prefix} | ({"continuation-token": token} if token else {})
        root = ElementTree.fromstring(get(BUCKET + "?" + urllib.parse.urlencode(query)))
        found += [(e.findtext(SPACE + "Key"), e.findtext(SPACE + "ETag").strip('"')) for e in root.iter(SPACE + "Contents")]
        token = root.findtext(SPACE + "NextContinuationToken")
        if not token:
            return found


def image(item: tuple[str, str]) -> tuple[np.ndarray, np.ndarray, np.ndarray, str]:
    """Pixels in Hounsfield units, position, spacing and series identifier."""
    import pydicom

    key, digest = item
    raw = get(BUCKET + urllib.parse.quote(key))
    if "-" not in digest and hashlib.md5(raw).hexdigest() != digest:
        raise ValueError(f"checksum mismatch: {key}")
    d = pydicom.dcmread(io.BytesIO(raw))
    if str(d.get("PatientIdentityRemoved", "")).upper() != "YES":
        raise ValueError("the header does not state that the identity was removed")
    if np.abs(np.array(d.ImageOrientationPatient, float) - [1, 0, 0, 0, 1, 0]).max() > 1e-3:
        raise ValueError("not an axial slice in the standard orientation")
    hu = d.pixel_array.astype(np.float32) * float(d.RescaleSlope) + float(d.RescaleIntercept)
    return np.clip(np.rint(hu), -1024, 3071).astype(np.int16), np.array(d.ImagePositionPatient, float), np.array(d.PixelSpacing, float), str(d.SeriesInstanceUID)


def fetch(entry: dict, workers: int = 16) -> tuple[np.ndarray, dict]:
    items = listing(entry["prefix"])
    if len(items) != entry["images"]:
        raise ValueError(f"{len(items)} objects instead of {entry['images']}")
    with ThreadPoolExecutor(workers) as pool:
        slices = sorted(pool.map(image, items), key=lambda s: s[1][2])
    if {s[3] for s in slices} != {entry["series_uid"]}:
        raise ValueError("wrong series")
    place = np.array([s[1] for s in slices])
    steps = np.diff(place[:, 2])
    if np.ptp(steps) > 0.02 or np.abs(place[:, :2] - place[0, :2]).max() > 0.01 or not np.allclose([s[2] for s in slices], slices[0][2]):
        raise ValueError("the slices do not form a regular volume")
    volume = np.stack([s[0] for s in slices])
    # DICOM axes: x to the patient's left, y to the back, z to the head.
    row, column = slices[0][2]
    return volume, {"series_uid": entry["series_uid"], "origin_mm": place[0].tolist(), "spacing_zyx_mm": [float(steps.mean()), float(row), float(column)],
                    "shape_zyx": list(volume.shape), "sha256": hashlib.sha256(volume.tobytes()).hexdigest()}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--case", action="append", help="only this case; may be repeated")
    args = parser.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    known = json.loads(MANIFEST.read_text(encoding="utf-8"))["cases"]
    failed = 0
    for case in known:
        if args.case and case["patient"] not in args.case:
            continue
        for role in ("arterial", "later"):
            name = args.out / f"{case['patient']}_{role}"
            if name.with_suffix(".json").exists():
                continue
            start = time.monotonic()
            try:
                volume, about = fetch(case[role])
            except (ValueError, OSError) as error:
                print(f"FAIL {name.name}: {error}", flush=True)
                failed += 1
                continue
            expected = case[role].get("sha256")
            if expected and expected != about["sha256"]:
                print(f"FAIL {name.name}: the volume differs from the one analysed", flush=True)
                failed += 1
                continue
            np.save(name.with_suffix(".npy"), volume)
            name.with_suffix(".json").write_text(json.dumps(about, indent=1) + "\n", encoding="utf-8")
            print(f"PASS {name.name} {volume.shape} {time.monotonic() - start:.0f} s", flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
