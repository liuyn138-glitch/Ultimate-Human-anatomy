"""One-command Windows replay with a new venv, locked wheel subset and local Playwright."""
import argparse
from io import BytesIO
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import sys
import tarfile
import urllib.request
import venv

ROOT = Path(__file__).resolve().parents[2]
PW = "1.63.0"
NODE_PACKAGES = {
    "playwright": "195a5ee9bfed7c6e9c03965950e32e5e4dbedaa02e740e5a530eb4b87dae050c",
    "playwright-core": "208593d4e1bcd8f8fe5f869cad1cc332dc7f1d70dc1d58c102dc3ac36e30f26c",
}


def node_package(name, cache, directory):
    archive = f"{name}-{PW}.tgz"
    if cache:
        data = (cache/archive).read_bytes()
    else:
        with urllib.request.urlopen(f"https://registry.npmjs.org/{name}/-/{archive}", timeout=90) as src:
            if not src.geturl().startswith("https://"):
                raise ValueError("insecure redirect")
            data = src.read(32_000_000)
    if hashlib.sha256(data).hexdigest() != NODE_PACKAGES[name]:
        raise ValueError("wrong Node archive "+name)
    dest = directory/name
    dest.mkdir(parents=True)
    with tarfile.open(fileobj=BytesIO(data), mode="r:gz") as stream:
        for item in stream:
            parts = PurePosixPath(item.name).parts
            if (not item.isfile() or len(parts) < 2 or parts[0] != "package" or ".." in parts or
                    "\\" in item.name or ":" in item.name):
                raise ValueError("bad member")
            path = dest.joinpath(*parts[1:])
            path.parent.mkdir(parents=True, exist_ok=True)
            with stream.extractfile(item) as src, path.open("xb") as out:
                shutil.copyfileobj(src, out)
    desc = json.loads((dest/"package.json").read_bytes())
    if desc["name"] != name or desc["version"] != PW:
        raise ValueError("wrong Playwright package")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, required=True, help="New path, preferably under build/")
    ap.add_argument("--data", type=Path, help="Preverified Figshare inputs. Otherwise download the four inputs")
    ap.add_argument("--wheelhouse", type=Path, help="Directory of pinned Python wheels for offline installation")
    ap.add_argument("--node-archives", type=Path, help="Directory with the two pinned Playwright .tgz files")
    ap.add_argument("--chrome", type=Path)
    ap.add_argument("--workers", type=int, default=5, choices=range(1, 17))
    args = ap.parse_args()
    if sys.version_info[:2] != (3, 12) or sys.platform != "win32" or sys.maxsize < 2**32:
        ap.error("the wheel lock targets Windows x64 CPython 3.12")
    dst = args.out.resolve()
    if dst.exists():
        ap.error("select a new directory")
    if not shutil.which("node"):
        ap.error("Node must be on PATH")
    dst.mkdir(parents=True)
    venv.EnvBuilder(with_pip=False).create(dst/"venv")
    py = dst/"venv/Scripts/python.exe"
    cmd = [sys.executable, "-m", "pip", "--isolated", "--disable-pip-version-check", "--python", str(py),
           "install", "--no-deps", "--only-binary=:all:", "--no-compile", "--require-hashes"]
    if args.wheelhouse:
        cmd += ["--no-index", "--find-links", str(args.wheelhouse.resolve())]
    else:
        cmd += ["--index-url", "https://pypi.org/simple"]
    subprocess.run([*cmd, "-r", ROOT/"examples/r3/windows-py312.lock"], cwd=ROOT, check=True)
    for name in NODE_PACKAGES:
        node_package(name, args.node_archives, dst/"node_modules")
    env = dict(os.environ, PYTHONNOUSERSITE="1", PYTHONDONTWRITEBYTECODE="1", NODE_PATH=str(dst/"node_modules"))
    for key in ("PYTHONPATH", "PYTHONHOME", "NODE_OPTIONS"):
        env.pop(key, None)
    command = [py, "-m", "tools.r3.reproduce", "--out", dst/"replay", "--workers", str(args.workers),
               "--exact", "--data", args.data.resolve() if args.data else dst/"inputs"]
    if not args.data:
        command.append("--fetch")
    if args.chrome:
        command.extend(["--chrome", args.chrome.resolve()])
    return subprocess.run(command, cwd=ROOT, env=env).returncode


if __name__ == "__main__":
    raise SystemExit(main())
