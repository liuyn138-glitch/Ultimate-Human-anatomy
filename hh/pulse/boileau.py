"""Read pinned public data as numbers only. No extraction or expression evaluation."""
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
import urllib.parse
import urllib.request
import zipfile

import numpy as np

from .physics import ROOT, ML, require
from .solver import sinusoids

MANIFEST = ROOT/"examples/r3/inputs.json"
SCHEMES = ("DCG", "FEM", "FVM", "LCG", "McC", "STM")


def sources():
    return [r for r in json.loads(MANIFEST.read_text("utf-8"))["files"] if r["role"] == "input"]


def checked(directory, row):
    p = Path(directory)/row["name"]
    require(p.is_file() and p.stat().st_size == row["bytes"], "missing or wrong size "+row["name"])
    data = p.read_bytes()
    require(sha256(data).hexdigest() == row["sha256"], "wrong input digest "+row["name"])
    return data


def acquire(directory, *, download):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    for row in sources():
        file = directory/row["name"]
        if download and not file.exists():
            require(file.parent == directory and row["url"].startswith("https://ndownloader.figshare.com/files/"),
                    "unapproved file or source")
            with urllib.request.urlopen(row["url"], timeout=90) as src:
                require(urllib.parse.urlsplit(src.geturl()).scheme == "https", "unsafe redirect")
                data = src.read(row["bytes"]+1)
            require(len(data) == row["bytes"] and sha256(data).hexdigest() == row["sha256"],
                    "unverified input "+row["name"])
            with file.open("xb") as out:
                out.write(data)
        checked(directory, row)


def tables(directory, case):
    row, = [r for r in sources() if r["name"].startswith("Benchmark"+str(case)+"_")]
    result = {}
    with zipfile.ZipFile(BytesIO(checked(directory, row))) as z:
        files = [f for f in z.infolist() if not f.is_dir()]
        require(len(files) == len(row["members"]) and
                {f.filename for f in files} == set(row["members"]), "unexpected data members")
        for item in files:
            require(item.file_size < 10_000_000, "large member")
            b = z.read(item)
            require(sha256(b).hexdigest() == row["members"][item.filename], "wrong member")
            name = Path(item.filename).stem
            if name == "README":
                continue
            if name == "inflow":
                result[name] = read_flow(b.decode("ascii"))
                continue
            a = np.loadtxt(BytesIO(b))
            require(a.ndim == 2 and a.shape[1] == (9 if case == 1 else 5) and
                    np.isfinite(a).all() and np.all(np.diff(a[:, 0]) >= 0), "table format")
            if case == 2:
                if name == "3D":
                    require(a.shape == (1100, 5) and
                            np.max(abs(a[:, 0]-np.arange(1100)*.001)) < 1e-10, "3D time grid")
                else:
                    a = a[(a[:, 0] >= 8.8-.0005) & (a[:, 0] < 9.9-.0005)].copy()
                    a[:, 0] -= 8.8
                    require(a.shape == (1100, 5) and
                            np.max(abs(a[:, 0]-np.arange(1100)*.001)) < 1e-10, "1D time grid")
            result[name] = a
    expected = ({s+"_"+suffix for s in SCHEMES for suffix in ("inviscid", "viscous")} if case == 1
                else set(SCHEMES) | {"3D", "inflow"})
    require(set(result) == expected, "missing reference file")
    return result


def read_flow(text):
    """Parse a fully constrained 26-term input, independent of observed 3D samples."""
    data, = [line.strip() for line in text.splitlines() if line.strip() and not line.startswith("#")]
    prefix = "inflow=(6.5"
    require(data.startswith(prefix) and data.endswith(")"), "inflow header")
    term = re.compile(r"([+-]\d+\.\d+)\*sin\((\d+)\*PI\*t/T([+-]\d+\.\d+)\)")
    index = len(prefix)
    waves = []
    for k in range(1, 27):
        found = term.match(data, index)
        require(found is not None and int(found[2]) == 2*k, "invalid inflow harmonic")
        waves.append((k, float(found[1])*ML, float(found[3])))
        index = found.end()
    require(index == len(data)-1, "unused inflow terms")
    return waves


def inflow(cfg, harmonics, *, negative=False):
    signal = sinusoids(6.5*ML, harmonics, cfg["period_s"])
    add = cfg["negative_control_s"] if negative else cfg["add_s"]
    return lambda t: signal(t+add)
