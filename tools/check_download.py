"""Check a single release download against a previously trusted Git receipt, offline."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.receipt import verify

FORMAL = ROOT/"reports/codex/acceptance/release.json"


def check_download(folder, record):
    # The independently obtained Git receipt authenticates the manifest as well.
    # verify() rejects missing, extra and duplicate names and checks actual file bytes.
    observed=verify(folder)
    files=record["files"]
    if observed!={name:r["sha256"] for name,r in files.items()}:
        raise ValueError("download differs from the trusted receipt")
    lengths={name:(folder/name).stat().st_size for name in observed}
    if (lengths!={name:r["bytes"] for name,r in files.items()} or
            sum(lengths.values())!=record["total_bytes"]):
        raise ValueError("download size or total changed")
    if not all(v["draft_matches"] is True and v["public_matches"] is True for v in files.values()):
        raise ValueError("unverified receipt")
    return len(files),sum(lengths.values())


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("download",type=Path)
    p.add_argument("--trusted-receipt",type=Path,default=FORMAL,
                   help="Obtain this separately from a trusted source commit")
    opt=p.parse_args()
    r=json.loads(opt.trusted_receipt.read_bytes())
    n,size=check_download(opt.download,r)
    print(r["tag"],r["source_commit"],n,"files",size,"bytes match")


if __name__=="__main__":
    main()
