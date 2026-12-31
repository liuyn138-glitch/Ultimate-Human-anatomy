"""Offline release drill. Trust the reviewed Git tree, authenticate bytes, rebuild in a fresh path."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from hh.atlas import FILES, sha
from tools.check_download import FORMAL, check_download

SOURCES = ROOT / "reports/codex/sources.lock.json"
RAW = "BodyParts3D-IS-A-inputs.zip"
COMPARE = ("atlas.json", "sources.lock.json", "summary.json", "renal.csv", "organs.csv",
           "experiments.json", "bindings.json", "frames.json", "coordinates.json", "renal.svg",
           "body_build.json", "renal_build.json", "body_geometry.json", "renal_geometry.json")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def data(path):
    return json.loads(path.read_bytes())


def recover(z, folder, lock):
    names = set(FILES) | {"sources.lock.json", "ATTRIBUTION.txt"}
    require(len(z.infolist()) == len(names) and set(z.namelist()) == names,
            "different source archive layout")
    require(set(lock) == set(FILES) and json.loads(z.read("sources.lock.json")) == lock,
            "different input lock")
    folder.mkdir(exist_ok=False)
    for name in (*FILES, "sources.lock.json"):
        if name in lock:
            require(z.getinfo(name).file_size == lock[name]["bytes"], "raw source length")
        out = folder / name
        with out.open("xb") as stream:
            stream.write(z.read(name))
        if name in lock:
            require(sha(out) == lock[name]["sha256"], "raw source hash")


def matching_reports(previous, current, old_hash, new_hash):
    require(previous.get("blend_sha256") == old_hash and current.get("blend_sha256") == new_hash,
            "unbound scene check")
    require({**current, "blend_sha256": old_hash} == previous,
            "reloaded scene or exchange check differs")


def compare(assets, work, receipt):
    build = work / "production"
    identical = {}
    scenes = {}
    with ZipFile(assets / "HealthHub-reports.zip") as z:
        for name in COMPARE:
            source = z.read(name)
            require(source == (build / name).read_bytes(), "report bytes differ: " + name)
            identical[name] = hashlib.sha256(source).hexdigest()
        for scope in ("body", "renal"):
            old_hash = receipt["files"][scope + ".blend"]["sha256"]
            new_hash = sha(build / (scope + ".blend"))
            glb = scope + ".glb"
            identical[glb] = sha(build / glb)
            require(identical[glb] == receipt["files"][glb]["sha256"], "GLB bytes differ")
            for suffix in ("_verified.json", "_glb_verified.json"):
                report = scope + suffix
                matching_reports(json.loads(z.read(report)), data(build / report), old_hash, new_hash)
            readback = data(build / (scope + "_verified.json"))
            require(not readback["fixture"] and not readback["external_paths"], "incomplete build")
            scenes[scope] = dict(original=old_hash, rebuilt=new_hash, bytes_equal=old_hash == new_hash,
                                 blender=readback["blender"], objects=readback["count"],
                                 faces=readback["faces"], checked_frames=readback["frames_checked"],
                                 verified_fields_match_except_bound_scene_hash=True,
                                 glb_readback_fields_match_except_bound_scene_hash=True)
    return dict(schema="healthhub.offline-drill.v1", release=receipt["tag"],
                release_commit=receipt["source_commit"],
                input_sha256=receipt["files"][RAW]["sha256"],
                identical_sha256=identical, scenes=scenes,
                scope="Model and signals only. No publication, renders or independent anatomical review.")


def run(assets, out):
    receipt = data(FORMAL)
    assets, out = assets.resolve(), out.resolve()
    require(check_download(assets, receipt) == (14, 520637382), "different release")
    out.mkdir(parents=True, exist_ok=False)
    raw = out / "raw"
    with ZipFile(assets / RAW) as z:
        recover(z, raw, data(SOURCES))
    build = out / "production"
    for args in (["healthhub.py", "run", "--offline", "--scope", "all", "--raw", raw, "--out", build],
                 ["healthhub.py", "verify", "--raw", raw, "--scope", "all", "--out", build],
                 ["tools/deliver.py", "--build", build, "--phase", "glb"]):
        subprocess.run([sys.executable, *args], cwd=ROOT, check=True)
    result = compare(assets, out, receipt)
    require(check_download(assets, receipt) == (14, 520637382), "download changed during drill")
    with (out / "drill.json").open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(result, stream, sort_keys=True, indent=2, allow_nan=False)
        stream.write("\n")
    print(len(result["identical_sha256"]), "byte-identical outputs", result["scenes"])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--assets", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    options = cli.parse_args()
    run(options.assets, options.out)
