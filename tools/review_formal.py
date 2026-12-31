"""Compare the final hosted review to an offline public download and local Blender/atlas evidence."""
import argparse
import csv
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from hh.atlas import sha, write_json
from tools.check_download import check_download, FORMAL
from tools.compare_release import read, require, same_scene_report


def compare_topology(geometry, path):
    """The hosted formal body audit omits the bulk geometry table. Check the earlier detailed table too."""
    rename={"vertices_stored":"vertices","vertices_merged":"welded_vertices",
            "boundary_edges_merged":"boundary_edges"}
    fields=("vertices_stored","vertices_merged","faces","boundary_edges_stored","boundary_edges_merged",
            "nonmanifold_edges","components","duplicate_faces","closed")
    with path.open(encoding="utf-8",newline="") as inp:
        rows=list(csv.DictReader(inp))
    require(len(rows)==len(geometry) and {r["fj"] for r in rows}==set(geometry), "different FJ set")
    for r in rows:
        g=geometry[r["fj"]]
        require(all(str(g[rename.get(k,k)])==r[k] for k in fields),"topology mismatch "+r["fj"])
        require(float(r["stated_volume_cm3"])==g["stated_volume_cm3"] and
                float(r["volume_cm3"])==float(format(g["signed_volume"]/1000,".6g")),
                "volume field mismatch "+r["fj"])
    return dict(meshes=len(rows),columns=list(fields),stated_volume_exact=True,signed_volume_digits=6,
                differences=0,table_sha256=sha(path))


def audit(cloud, download, body, renal, scene):
    receipt=read(FORMAL)
    count,size=check_download(download,receipt)
    require(count==14 and sha(download/"SHA256SUMS") in (cloud/"RELEASE_V010.md").read_text(encoding="utf-8"),
            "wrong release")
    require(read(download/"build.json")["source_commit"]==receipt["source_commit"],"wrong source")
    home=cloud/"results/v010"
    report=read(scene)
    same_scene_report(report,download/"body.blend","body")
    require(report==read(home/"body_scene.json"),"full scene report differs")
    same_scene_report(read(renal/"scene.json"),download/"renal.blend","renal")
    local=read(body/"atlas_audit.json")
    geometry=local.pop("geometry")
    require(local==read(home/"body_atlas.json") and len(local["checks"])==66,"full atlas report differs")
    require([r["code"] for r in local["checks"] if r["status"]=="FAIL"]==["G_PAIRS"],"source issue drift")
    region=read(renal/"atlas/atlas_audit.json")
    require(region==read(home/"renal_atlas.json") and region["verdict"]=="PASS" and len(region["checks"])==64,
            "renal report differs")
    require(len(geometry)==2234,"missing body rows")
    return dict(schema="healthhub.release.independent_comparison.v1",tag=receipt["tag"],
                source=receipt["source_commit"],review_manifest=sha(download/"SHA256SUMS"),
                files=count,total_bytes=size,body_checks=66,renal_checks=64,
                hosted_body_scene_equal=True,hosted_body_omits_geometry=True,raw_laterality="FAIL",
                prior_mesh_table=compare_topology(geometry,cloud/"results/atlas_body_meshes.csv"))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cloud",type=Path,default=ROOT/"reports/claude")
    for name in ("download","body","renal","scene","out"):
        p.add_argument("--"+name,type=Path,required=True)
    args=p.parse_args()
    if args.out.exists():
        p.error("choose a fresh output")
    write_json(args.out,audit(args.cloud,args.download,args.body,args.renal,args.scene))
    print("Matched 14 files, 130 checks, full scene report and 2,234 available detailed rows.")
