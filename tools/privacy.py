"""Check locally generated Blender and GLB files for common private path markers.
Only run on our own build. Never emit matching contents or machine paths.
"""
import argparse
import ctypes as ct
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from hh.atlas import sha, write_json


def frames(path, libpath):
    data = path.read_bytes()
    if data.startswith(b"BLENDER") or path.suffix == ".glb":
        yield data
        return
    # Use the trusted local libzstd from the installed Git distribution.
    lib = ct.CDLL(str(libpath.resolve(strict=True)))
    size, buf = ct.c_size_t, ct.c_void_p
    find = lib.ZSTD_findFrameCompressedSize
    bound = lib.ZSTD_decompressBound
    decompress = lib.ZSTD_decompress
    find.argtypes = bound.argtypes = [buf, size]
    find.restype = decompress.restype = size
    bound.restype = ct.c_uint64
    decompress.argtypes = [buf, size, buf, size]
    start = ct.cast(ct.c_char_p(data),buf).value
    pos = 0
    while pos < len(data):
        pointer = start + pos
        length = find(pointer,len(data)-pos)
        if not 0 < length <= len(data)-pos:
            raise ValueError("invalid zstd frame")
        capacity = bound(pointer,length)
        if capacity > 512*1024**2:
            raise ValueError("frame too large")
        out = ct.create_string_buffer(capacity)
        n = decompress(out,capacity,pointer,length)
        if n > capacity:
            raise ValueError("invalid compressed data")
        yield out.raw[:n]
        pos += length


def scan(chunks):
    tail = b""
    total = 0
    patterns = [rb"[a-z]:[\\/](?:users|documents and settings|program files)[\\/]",
                rb"/(?:home|users)/[a-z0-9_.-]+/", rb"appdata[\\/]", rb"healthhub-codex[\\/]",
                rb"github_pat_[0-9a-z_]{12,}", rb"gh[pousr]_[a-z0-9]{20,}",
                rb"-----begin [a-z ]*private key-----"]
    combined = re.compile(b"|".join(patterns), re.IGNORECASE)
    home = str(Path.home()).encode("utf-8").lower()
    for part in chunks:
        total += len(part)
        data = tail + part
        low = data.lower()
        tokens = (b":/", b":\\", b"/home/", b"/users/", b"appdata", b"healthhub-codex",
                  b"github_pat_", b"ghp_", b"gho_", b"ghu_", b"ghs_", b"ghr_", b"-----begin ")
        if home in low or (any(k in low for k in tokens) and combined.search(data)):
            raise ValueError("private marker detected, stop publication")
        tail = data[-512:]
    if not total:
        raise ValueError("empty file")
    return total


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--build", type=Path, required=True)
    p.add_argument("--zstd", type=Path, default=Path(os.getenv("ProgramFiles","."))/
                   "Git/mingw64/bin/libzstd.dll")
    args = p.parse_args()
    results = {}
    for name in ("renal.blend","body.blend","renal.glb","body.glb"):
        file = args.build/name
        results[name] = dict(checked_bytes=scan(frames(file,args.zstd)), sha256=sha(file))
        print("Checked",name)
    write_json(args.build/"privacy.json",dict(
        method="decompressed Blender bytes and plain GLB, common path and credential markers",
        marker_hits=0,files=results))
