"""Suspended. Historical narrow source path for the two Figshare v1 inputs.

Never enumerate a cache, accept an animal parameter, or invoke an archive downloader.
No cache is needed by the synthetic CLI. The URLs of signed redirects stay in memory.
"""
from hashlib import md5, sha256
from io import BytesIO
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, build_opener

import numpy as np

from hh.r5a import CFG, CHANNELS, ROOT, Unavailable, require, require_record_access, strict_load
from hh.r5a.beats import archive_partition, flows, samples

STORAGE = {
    57290117: "/figshare-com-storage/57290117/716intervals1.txt",
    57290330: "/figshare-com-storage/57290330/rab716rawdata1.txt",
}
SHA = {
    57290117: "2becdeade3059bf94c28c074c1c61d4488998e6527695b1f4d1b62a28a303179",
    57290330: "00b070b4a4c066fac8360e5c4b51795b4280d56b0e3dca7ab86135228a115126",
}


def allowed():
    access = CFG["access"]
    require(access["allow_only"] == "716/1" and access["confirmation_open"] is False,
            "record access not authorized")
    manifest = (ROOT/"validation/data/rabbit_renal.json").read_bytes()
    require(sha256(manifest).hexdigest() == access["source_manifest_sha256"], "source manifest changed")
    # Read metadata only. Do not traverse the other records, even for verification.
    source = strict_load(manifest)
    require(source["doi"] == access["doi"] and source["development"] == ["716"], "wrong study")
    segment = source["rabbits"]["716"]["recordings"]["1"]
    entries = access["files"]
    require(len(entries) == 2 and {x["id"] for x in entries} == set(STORAGE), "scope mismatch")
    for entry in entries:
        require(all(segment[entry["role"]][k] == entry[k] for k in ("id", "bytes", "md5")),
                "disagreement with source manifest")
    return entries


class Redirect(HTTPRedirectHandler):
    def __init__(self, number):
        require(number in STORAGE, "sealed input")
        self.number = number

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        p = urlsplit(newurl)
        require(p.scheme == "https" and p.hostname and p.hostname.endswith(".r2.cloudflarestorage.com")
                and not p.username and not p.password and p.port in (None, 443)
                and p.path == STORAGE[self.number], "unexpected storage redirect")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def check(content, entry):
    require(len(content) == entry["bytes"], "file size mismatch")
    require(md5(content, usedforsecurity=False).hexdigest() == entry["md5"], "source MD5 mismatch")
    digest = sha256(content).hexdigest()
    require(digest == SHA[entry["id"]], "SHA-256 mismatch")
    return dict(entry, sha256=digest)


def access_files(directory, *, fetch=False):
    require_record_access()
    folder = Path(directory)
    if fetch:
        folder.mkdir(exist_ok=True, parents=True)
    require(folder.is_dir() and not folder.is_symlink(), "local 716 cache required")
    docs, receipt = {}, {}
    for entry in allowed():
        number, role = entry["id"], entry["role"]
        path = folder/str(number)
        require(not path.is_symlink(), "linked input")
        if path.exists():
            require(path.is_file() and path.stat().st_size == entry["bytes"], "incorrect cached file")
            content = path.read_bytes()
        else:
            require(fetch, "missing 716 file in offline cache")
            try:
                with build_opener(Redirect(number)).open("https://ndownloader.figshare.com/files/"+str(number),
                                                         timeout=90) as response:
                    require(response.status == 200, "not a full response")
                    content = response.read(entry["bytes"]+1)
            except OSError as exc:
                raise Unavailable("716 transfer failed " + type(exc).__name__) from None
            check(content, entry)
            with path.open("xb") as out:
                out.write(content)
        receipt[role] = check(content, entry)
        docs[role] = content
    return docs, receipt


def read_development(directory):
    docs, receipt = access_files(directory)
    try:
        data = np.loadtxt(BytesIO(docs["data"]), delimiter="\t", ndmin=2)
        marks = np.loadtxt(BytesIO(docs["beats"]), delimiter="\t", ndmin=2)[:, 0]
    except (ValueError, IndexError):
        raise Unavailable("716 layout mismatch") from None
    require(data.shape[1] == 4 and np.isfinite(data).all(), "expected four finite columns")
    t = samples(data[:, 0])
    partition = archive_partition(t, marks)
    q = {ch: flows(data[:, j], "mL/min") for j, ch in enumerate(CHANNELS, 2)}
    return data[:, 1], q, partition, dict(input=receipt, duration_s=float(t[-1]-t[0]),
                                         samples=len(t), max_step_error_s=float(abs(np.diff(t)-.001).max()))
