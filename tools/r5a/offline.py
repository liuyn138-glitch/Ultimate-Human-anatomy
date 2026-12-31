"""One-command Windows x64 replay with two hash-locked, locally supplied wheels."""
import argparse
from pathlib import Path
import os
import subprocess
import sys
import venv

ROOT = Path(__file__).resolve().parents[2]


def main():
    ap = argparse.ArgumentParser(allow_abbrev=False)
    ap.add_argument("--wheels", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=4, choices=range(1, 9))
    a = ap.parse_args()
    if sys.version_info[:2] != (3, 12) or sys.platform != "win32":
        ap.error("locked wheels require Windows x64 CPython 3.12; use python -m hh.r5a on other targets")
    if not a.wheels.is_dir() or str(a.wheels).startswith(("\\\\", "//")):
        ap.error("provide a local directory with the two locked wheels")
    if a.out.exists() or a.out.is_symlink():
        ap.error("fresh output folder required")
    target = a.out.resolve()
    target.mkdir(parents=True, exist_ok=False)
    env = target/"environment"
    venv.EnvBuilder(with_pip=False).create(env)
    python = env/"Scripts"/"python.exe"
    options = dict(cwd=ROOT, check=True,
                   env=dict(os.environ, PIP_CONFIG_FILE=os.devnull, PYTHONNOUSERSITE="1",
                            PYTHONDONTWRITEBYTECODE="1"))
    subprocess.run([sys.executable, "-I", "-m", "pip", "--isolated", "--python", python,
                    "--disable-pip-version-check", "install", "--no-index", "--no-deps", "--no-cache-dir",
                    "--only-binary=:all:", "--no-input", "--require-hashes", "--find-links",
                    a.wheels.resolve(), "-r", ROOT/"examples/r5a/windows-py312.lock"], **options)
    subprocess.run([python, "-B", "-m", "hh.r5a", "synthetic", "--out", target/"results",
                    "--workers", str(a.workers)], **options)


if __name__ == "__main__":
    main()
