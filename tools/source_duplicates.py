"""Trace identical scene signatures to distinct, pinned source OBJ files."""
import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from hh.atlas import ARCHIVE, EXPECTED, ROI, members, read_obj, sha

LOCK = ROOT / "reports/codex/sources.lock.json"
PAIRS = {("FJ1846", "FJ2013"), ("FJ1916", "FJ2386"), ("FJ1924", "FJ2394"),
         ("FJ2440", "FJ2769"), ("FJ2772", "FJ3201")}


def groups(inventory):
    matching = defaultdict(list)
    for fj, record in sorted(inventory.items()):
        matching[record["signature"]].append(fj)
    pairs = {tuple(group) for group in matching.values() if len(group) > 1}
    if pairs != PAIRS or any(fj in ROI for group in pairs for fj in group):
        raise ValueError("changed duplicate groups, review source and conversion")
    return sorted(pairs)


def trace(build, raw):
    checksum = json.loads(LOCK.read_text(encoding="utf8"))[ARCHIVE]["sha256"]
    if sha(raw / ARCHIVE) != checksum:
        raise ValueError("not the reviewed archive")
    inventory = json.loads((build / "body_geometry.json").read_text(encoding="utf8"))
    atlas = json.loads((build / "atlas.json").read_text(encoding="utf8"))
    items = {item["fj"]: item for item in atlas["items"]}
    findings = []
    with zipfile.ZipFile(raw / ARCHIVE) as z:
        paths = members(z)
        if len(paths) != EXPECTED or inventory.keys() != paths.keys() or paths.keys() != items.keys():
            raise ValueError("unexpected FJ set")
        for left, right in groups(inventory):
            a, b = z.read(paths[left]), z.read(paths[right])
            source = read_obj(a.splitlines())
            if a == b or source != read_obj(b.splitlines()):
                raise ValueError("expected distinct files with identical indexed OBJ geometry")
            if items[left]["primary"] != items[right]["primary"]:
                raise ValueError("primary FMA mismatch")
            ref = inventory[left]
            if (len(source[0]), len(source[1])) != (ref["vertices"], ref["faces"]):
                raise ValueError("scene and OBJ sizes differ")
            findings.append(dict(ids=[left, right], fma=items[left]["primary"], name=items[left]["name"],
                                 vertices=ref["vertices"], faces=ref["faces"], scene_signature=ref["signature"],
                                 source_sha256=[hashlib.sha256(d).hexdigest() for d in (a, b)]))
    return dict(archive_sha256=checksum, fj_count=len(inventory),
                distinct_indexed_mesh_signatures=len({m["signature"] for m in inventory.values()}),
                upstream_duplicates=findings, renal_affected=False,
                scope="Ordered coordinates and polygon indices. No removal or geometric tolerance.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", type=Path, required=True)
    parser.add_argument("--raw", type=Path, default=Path("data/raw"))
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    result = trace(args.build, args.raw)
    with args.out.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(result, stream, indent=2, ensure_ascii=False)
        stream.write("\n")
    print("Upstream duplicate groups confirmed", len(result["upstream_duplicates"]))


if __name__ == "__main__":
    main()
