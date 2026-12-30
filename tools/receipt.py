"""Verify SHA256SUMS and compare every re-downloaded release asset including the manifest."""
import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from hh.atlas import sha, write_json


def verify(folder):
    manifest = folder/"SHA256SUMS"
    if not manifest.is_file() or manifest.is_symlink():
        raise ValueError("manifest missing")
    files = {}
    for line in manifest.read_text(encoding="ascii").splitlines():
        m = re.fullmatch(r"([0-9a-f]{64})  ([A-Za-z0-9][A-Za-z0-9._-]*)",line)
        if not m or m[2] in files or m[2]=="SHA256SUMS":
            raise ValueError("invalid manifest")
        files[m[2]] = m[1]
    if not files or set(files)|{"SHA256SUMS"} != {p.name for p in folder.iterdir()}:
        raise ValueError("unexpected asset set")
    for name, digest in files.items():
        file = folder/name
        if not file.is_file() or file.is_symlink() or sha(file)!=digest:
            raise ValueError("digest mismatch "+name)
    files["SHA256SUMS"] = sha(manifest)
    return files


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("local",type=Path)
    parser.add_argument("download",type=Path)
    parser.add_argument("--out",type=Path)
    args = parser.parse_args()
    if args.local.samefile(args.download):
        raise ValueError("need a separate download")
    baseline = verify(args.local)
    if baseline!=verify(args.download):
        raise ValueError("local and retrieved files disagree")
    result = {name:dict(sha256=digest, bytes=(args.download/name).stat().st_size)
              for name,digest in baseline.items()}
    print("Matched",len(result),"files,",sum(i["bytes"] for i in result.values()),"bytes")
    if args.out:
        write_json(args.out,result)
