"""Select only named public vascular geometry and the project licence. No images."""
from __future__ import annotations

import argparse
import hashlib
import io
import json
from pathlib import Path
import struct
import time
import urllib.request
import zipfile
import zlib

# Project identifiers and archive sizes from the repository's two official CSVs.
MODELS = {
    "0028_H_ABAO_H": (309835336, "0003_0001", "yf229sh3846",
                      ("Left_Renal", "Right_Renal"), ("Left_Renal", "Right_Renal")),
    "0029_H_ABAO_H": (310714444, "0006_0001", "ff136vw5791",
                      ("left_renal", "right_renal"), ("renal_left", "renal_right")),
    "0030_H_ABAO_H": (199662152, "0110_0001", "ph191xd6718",
                      ("L_sup_renal", "L_inf_renal", "R_sup_renal", "R_inf_renal"),
                      ("left_sup_renal", "left_renal", "right_renal", "right_inf_renal")),
}
ROOT = "https://www.vascularmodel.com/svprojects/"
TAIL = 128 * 1024
MAX_BYTES = 12 * 1024**2
LOCK = Path(__file__).resolve().parents[1]/"research/renal_lumen/vmr.lock.json"


def contract(project):
    _, job, _, faces, contours = MODELS[project]
    mesh = f"Simulations/{job}/mesh-complete/"
    allowed = {"LICENSE": "LICENSE"}
    for face in faces:
        allowed[face+".vtp"] = mesh+"mesh-surfaces/"+face+".vtp"
    for label in contours:
        allowed[label+".ctgr"] = "Segmentations/"+label+".ctgr"
        allowed[label+".pth"] = "Paths/"+label+".pth"
    allowed["exterior.vtp"] = mesh+"mesh-complete.exterior.vtp"
    allowed["walls.vtp"] = mesh+"walls_combined.vtp"
    allowed["faces.mdl"] = f"Models/{job}.mdl"
    return {key: project+"/"+path for key, path in allowed.items()}


def read_range(project, start, n):
    length = MODELS[project][0]
    if n < 1 or n > MAX_BYTES or start < 0 or start+n > length:
        raise ValueError("outside reviewed ZIP bounds")
    url = ROOT+project+".zip"
    interval = f"bytes={start}-{start+n-1}"
    request = urllib.request.Request(url, headers={"User-Agent":"HealthHub-geometry-research",
        "Range":interval, "Accept-Encoding":"identity"})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(request, timeout=45) as r:
                if (r.geturl() != url or r.status != 206 or
                        r.headers.get("Content-Range") != f"bytes {start}-{start+n-1}/{length}"):
                    raise ValueError("changed archive or range response")
                data = r.read(n+1)
                if len(data) == n:
                    return data
        except OSError:
            if attempt == 3:
                raise
        time.sleep(1 << attempt)
    raise OSError("truncated VMR response")


def payload(data, record):
    """Match the local header to the central-directory entry and verify the CRC."""
    if len(data) < 30 or not 0 < record.file_size <= MAX_BYTES:
        raise ValueError("invalid local header or size")
    h = struct.unpack_from("<4s5H3I2H", data)
    if (h[0] != b"PK\x03\x04" or h[2] & 1 or h[2] != record.flag_bits
            or h[3] != record.compress_type or h[10] > 4096 or
            data[30:30+h[9]] != record.filename.encode("ascii")):
        raise ValueError("local header mismatch")
    i = 30+h[9]+h[10]
    if not h[2] & 8 and (h[6], h[7], h[8]) != (record.CRC, record.compress_size, record.file_size):
        raise ValueError("local sizes or CRC differ")
    if i+record.compress_size != len(data):
        raise ValueError("wrong member boundary")
    body = data[i:i+record.compress_size]
    if len(body) != record.compress_size:
        raise ValueError("incomplete local member")
    if record.compress_type == zipfile.ZIP_DEFLATED:
        stream = zlib.decompressobj(-15)
        body = stream.decompress(body, record.file_size+1)
        if not stream.eof or stream.unused_data:
            raise ValueError("invalid deflate stream")
    elif record.compress_type != zipfile.ZIP_STORED:
        raise ValueError("unsupported compression")
    if len(body) != record.file_size or zlib.crc32(body) != record.CRC:
        raise ValueError("bad CRC")
    return body


def verify(project, folder):
    """Recheck the original named geometry even if the local manifest was replaced."""
    expected = json.loads(LOCK.read_bytes())[project]
    dest = folder/project
    stamp = dest/"manifest.json"
    if stamp.is_symlink() or json.loads(stamp.read_bytes()) != expected:
        raise ValueError("local manifest mismatch")
    if dest.is_symlink() or set(expected["members"]) != set(contract(project)):
        raise ValueError("unreviewed selection")
    for alias, name in contract(project).items():
        p, record = dest/alias, expected["members"][alias]
        if (record["member"] != name or p.is_symlink() or not p.is_file() or
                p.stat().st_size != record["bytes"] or p.stat().st_size > MAX_BYTES or
                hashlib.sha256(p.read_bytes()).hexdigest() != record["sha256"]):
            raise ValueError("unverified geometry "+alias)
    return expected


def fetch(project, folder, license_only=False):
    size, _, doi, _, _ = MODELS[project]
    dest = folder/project
    expected = json.loads(LOCK.read_bytes())[project]
    if dest.is_symlink() or set(expected["members"]) != set(contract(project)):
        raise ValueError("unexpected target or project")
    dest.mkdir(exist_ok=True, parents=True)
    start = size-TAIL
    tail = read_range(project, start, TAIL)
    # ZipFile adjusts entry offsets by the length of its input prefix. The
    # slice starts at 'start', so restore that offset to address each header.
    with zipfile.ZipFile(io.BytesIO(tail)) as z:
        members = {entry.filename: entry for entry in z.infolist()}
        if len(members) != len(z.infolist()):
            raise ValueError("duplicate archive member")
    manifest = {"id": project, "sdr": "https://doi.org/10.25740/"+doi, "bytes": size,
                "source": ROOT+project+".zip", "members": {}}
    for alias, member in contract(project).items():
        if license_only and alias != "LICENSE":
            continue
        info = members[member]
        if not (0 < info.file_size <= MAX_BYTES and 0 < info.compress_size <= MAX_BYTES-512):
            raise ValueError("unreviewed member size")
        reviewed = expected["members"][alias]
        if info.file_size != reviewed["bytes"] or member != reviewed["member"]:
            raise ValueError("changed project, review metadata first")
        path = dest/alias
        if path.is_symlink():
            raise ValueError("unexpected symlink")
        if path.is_file():
            if path.stat().st_size != info.file_size:
                raise ValueError("unexpected cached length")
            data = path.read_bytes()
            if zlib.crc32(data) != info.CRC or len(data) != info.file_size:
                raise ValueError("cache drift, choose a fresh folder")
        else:
            offset = start+info.header_offset
            header = read_range(project, offset, 30)
            name_bytes, extra = struct.unpack_from("<2H", header, 26)
            if name_bytes != len(member) or extra > 4096:
                raise ValueError("unreviewed ZIP local fields")
            content = read_range(project, offset+30, name_bytes+extra+info.compress_size)
            data = payload(header+content, info)
        if hashlib.sha256(data).hexdigest() != reviewed["sha256"]:
            raise ValueError("hash drift, review new source before use")
        if not path.exists():
            with path.open("xb") as f:
                f.write(data)
        manifest["members"][alias] = {"member":member, "bytes":len(data),
                                      "sha256": hashlib.sha256(data).hexdigest()}
        print(project,alias,len(data),flush=True)
    if not license_only:
        record = (json.dumps(manifest, indent=2, sort_keys=True)+"\n").encode()
        saved = dest/"manifest.json"
        if saved.is_symlink() or manifest != expected:
            raise ValueError("unreviewed metadata")
        if saved.exists():
            if saved.read_bytes() != record:
                raise ValueError("changed selection")
        else:
            with saved.open("xb") as f:
                f.write(record)
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--project", choices=list(MODELS))
    parser.add_argument("--license-only", action="store_true")
    parser.add_argument("--offline", action="store_true", help="Check all named members without network access")
    args = parser.parse_args()
    if args.offline and args.license_only:
        parser.error("--offline requires a complete local geometry selection")
    for case in ([args.project] if args.project else MODELS):
        if args.offline:
            print(case, len(verify(case, args.out)["members"]), "files verified")
        else:
            fetch(case, args.out, args.license_only)
