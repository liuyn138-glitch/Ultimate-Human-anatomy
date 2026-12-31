"""Compare two local review sheets. Decisions are unverified observations, not an approval."""
from collections import Counter
import argparse
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from hh.atlas import sha
from research.renal_lumen.ports import check_meta, read, record
from research.renal_lumen.surfaces import require

KEYS=[k+"_"+r for k in ("RRA","RRV","LRA","LRV") for r in ("IN","OUT")]
DECISIONS=("retain","revise","unknown")
REASONS=("none","area","clearance","branch","orientation","resolution")
VALID={"shift_mm":(-2,-1,-.5,0,.5,1,2),"tilt_u_deg":(-10,-5,0,5,10),"tilt_v_deg":(-10,-5,0,5,10)}
LABELS=ROOT/"reports/codex/lumen/ports.json"


def sheet(path,digest):
    require(path.is_file() and path.stat().st_size<=16384,"expected an exported sheet of up to 16 KiB")
    obj=read(path)
    require(type(obj) is dict and list(obj)==["schema","ports_sha256","frame","scale","choices"] and
            obj["schema"]=="healthhub.port-review.v1" and obj["ports_sha256"]==digest
            and obj["frame"]=="BP3D-mm" and obj["scale"]==.85 and
            isinstance(obj["choices"],list) and len(obj["choices"])==len(KEYS),"sheet version or batch")
    for port,r in zip(KEYS,obj["choices"],strict=True):
        require(type(r) is dict and list(r)==["port_id","decision","reason","mode","value"]
                and r["port_id"]==port and r["decision"] in ("pending",*DECISIONS)
                and r["reason"] in REASONS and type(r["mode"]) is str and r["mode"] in VALID
                and type(r["value"]) in (int,float) and r["value"] in VALID[r["mode"]],"invalid choice")
        if r["value"]==int(r["value"]):
            r["value"]=int(r["value"])
    require(path.read_text(encoding="utf-8")==json.dumps(obj,indent=2)+"\n","use unmodified browser export")
    return obj["choices"]


def compare(a,b):
    tab=Counter()
    pairs=[]
    for left,right in zip(a,b,strict=True):
        u,v=left["decision"],right["decision"]
        if u!="pending" and v!="pending":
            tab[u,v]+=1
        def coord(r):
            return None if not r["value"] else (r["mode"],r["value"])
        pairs.append(dict(port_id=left["port_id"],a=u,b=v,reason_a=left["reason"],reason_b=right["reason"],
                          same_trial=coord(left)==coord(right),trial_a=coord(left),trial_b=coord(right),
                          needs_resolution=(u!="retain" or v!="retain" or
                                            left["reason"]!="none" or right["reason"]!="none")))
    n=sum(tab.values())
    agree=sum(tab[k,k] for k in DECISIONS)
    expected_num=sum(sum(tab[u,v] for v in DECISIONS)*sum(tab[v,u] for v in DECISIONS) for u in DECISIONS)
    # Cohen's kappa using exact marginal counts. No inferential statistics on eight correlated items.
    denom=n*n-expected_num
    return dict(schema="healthhub.port-comparison.v1",same_contents=a==b,
        note="Reader identity, independence and correctness cannot be inferred. No approval is implied.",
        labels=DECISIONS,table=[[tab[u,v] for v in DECISIONS] for u in DECISIONS],
        jointly_recorded=n,missing=len(KEYS)-n,matching=agree,
        observed_agreement=agree/n if n else None,
        unweighted_kappa=(n*agree-expected_num)/denom if denom else None,
        ports=pairs)


def run(first,second,out,labels=LABELS):
    check_meta(read(labels))
    digest=sha(labels)
    a,b=sheet(first,digest),sheet(second,digest)
    summary=compare(a,b)
    summary["ports_sha256"]=digest
    record(out,summary)
    print("Joint decisions",summary["jointly_recorded"],"matching",summary["matching"],
          "same contents",summary["same_contents"])


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("first",type=Path)
    p.add_argument("second",type=Path)
    p.add_argument("--labels",type=Path,default=LABELS)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    run(a.first,a.second,a.out,a.labels)
