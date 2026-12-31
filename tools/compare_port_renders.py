"""Compare reproducibility across two already checked render batches."""
from pathlib import Path
import argparse
import sys
import numpy as np
from PIL import Image

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from research.renal_lumen.ports import read,record
from research.renal_lumen.surfaces import require
from tools.port_views import public_png, VIEW_NAMES
from hh.atlas import sha


def compare(first,second):
    a,b=[read(d/"scene/reimported.json") for d in (first,second)]
    require(a==b and all(sha(d/"scene/renal-ports.glb")==a["glb_sha256"]
                         for d in (first,second)),"exchange differs")
    results=[]
    for name in sorted(VIEW_NAMES):
        images=[]
        for folder in (first,second):
            path=folder/"public-views"/name
            public_png(path)
            with Image.open(path) as im:
                require(im.mode=="RGBA","transparent rendering expected")
                x=np.asarray(im,dtype=float)
                images.append(x[:,:,:3]*x[:,:,3:]/255.+255-x[:,:,3:])
        require(images[0].shape==images[1].shape,"view shape")
        maximum=np.max(abs(images[0]-images[1]),axis=2)
        results.append(dict(image=name,pixels=maximum.size,peak_8bit=float(maximum.max()),
                            pixels_above_one=int((maximum>1).sum())))
    return dict(glb_sha256=a["glb_sha256"],views=results,
                pixels=sum(r["pixels"] for r in results),pixels_above_one=sum(r["pixels_above_one"] for r in results))


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("first",type=Path)
    cli.add_argument("second",type=Path)
    cli.add_argument("--out",type=Path,required=True)
    args=cli.parse_args()
    data=compare(args.first,args.second)
    record(args.out,data)
    print(data["pixels_above_one"],"of",data["pixels"],"above one")
