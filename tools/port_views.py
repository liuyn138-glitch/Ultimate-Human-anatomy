"""Remove file names, EXIF and render timings from local Cycles PNGs without changing pixels."""
import argparse
import io
from pathlib import Path
import struct
import sys
import zlib

from PIL import Image

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from hh.atlas import sha
from research.renal_lumen.ports import read,record
from research.renal_lumen.surfaces import require
from research.renal_lumen.trunks import TARGETS,ROLES
from tools.privacy import scan

SIGNATURE=b"\x89PNG\r\n\x1a\n"
ALLOWED={b"IHDR",b"IDAT",b"IEND",b"gAMA",b"sRGB",b"cHRM"}
VIEW_NAMES={"atlas.png","overview.png"}|{k+"_"+r+".png" for k in TARGETS for r in ROLES}


def sanitized(src):
    require(src.startswith(SIGNATURE) and len(src)<64*1024**2,"PNG size or signature")
    dest=bytearray(SIGNATURE)
    seen=[]
    pos=len(SIGNATURE)
    while pos<len(src):
        require(pos+12<=len(src),"truncated chunk")
        n,kind=struct.unpack_from(">I4s",src,pos)
        stop=pos+12+n
        require(stop<=len(src) and zlib.crc32(src[pos+4:stop-4])==int.from_bytes(src[stop-4:stop],"big"),
                "invalid PNG checksum")
        if kind in ALLOWED:
            dest.extend(src[pos:stop])
            seen.append(kind)
        else:
            require(kind[0]&32,"unknown critical PNG chunk")
        pos=stop
    require(seen[0]==b"IHDR" and seen.count(b"IHDR")==1 and seen[-1]==b"IEND" and
            seen.count(b"IEND")==1 and b"IDAT" in seen,"PNG structure")
    with Image.open(io.BytesIO(src)) as a,Image.open(io.BytesIO(dest)) as b:
        require(a.mode==b.mode and a.mode in ("RGB","RGBA") and a.size==b.size and
                a.tobytes()==b.tobytes(),"pixel changes")
    scan([bytes(dest)])
    return bytes(dest)


def public_png(path):
    raw=path.read_bytes()
    require(sanitized(raw)==raw,"PNG contains ancillary metadata")
    return raw


def publish_views(source,out):
    info=read(source/"views.json")
    require(set(info)=={"device","blender","engine","views"} and len(info["views"])==len(VIEW_NAMES)
            and {r["image"] for r in info["views"]}==VIEW_NAMES,"render inventory")
    out.mkdir(parents=True,exist_ok=False)
    for row in info["views"]:
        path=source/row["image"]
        require(sha(path)==row["sha256"],"view hash drift")
        dest=out/path.name
        with dest.open("xb") as f:
            f.write(sanitized(path.read_bytes()))
        public_png(dest)
        row["sha256"]=sha(dest)
    record(out/"views.json",info)
    scan([(out/"views.json").read_bytes()])
    print("Verified 10 public renders, ancillary fields removed, pixels equal.")


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--source",type=Path,required=True)
    cli.add_argument("--out",type=Path,required=True)
    args=cli.parse_args()
    publish_views(args.source,args.out)
