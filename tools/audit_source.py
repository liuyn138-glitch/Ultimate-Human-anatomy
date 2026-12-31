"""Reconcile source-level exceptions without silently passing a failed anatomical audit."""
import argparse
import csv
import json
from pathlib import Path
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hh.atlas import ARCHIVE, EXPECTED, FILES, ROI, members, read_obj, sha
from hh.source_flags import WARNINGS, assess_pairs, verify_exceptions, label_atlas
from tools.source_duplicates import trace


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def check_labels(atlas, rows):
    items = atlas["items"]
    data = {v["fj"]: v for v in items}
    visible = {r["FJ"]: r for r in rows}
    if not (len(data) == len(items) == len(visible) == len(rows)) or set(data) != set(visible):
        raise ValueError("unequal or duplicate lookup IDs")
    originals = [dict(fj=v["fj"], primary=v["primary"], name=v["name"], role=v.get("role")) for v in items]
    expected = label_atlas(originals)
    if atlas["audit"]["source_exceptions"] != expected:
        raise ValueError("unexpected warning index")
    for fj, item in data.items():
        flag = expected.get(fj, {})
        row = visible[fj]
        if (item.get("source_warning", {}) != flag or row["来源警告"] != flag.get("kind", "")
                or row["关联FJ"] != (flag.get("related_fj") or "") or row["English"] != item["name"]
                or row["FMA"] != item["primary"] or row["中文检索词"] != item["zh"]
                or (flag and not item["zh"].startswith("【"+WARNINGS[flag["kind"]][0]+"】"))):
            raise ValueError("source warning or label lost: " + fj)
        if fj in ROI and flag:
            raise ValueError("unexpected renal flag")
    return expected


def compare_cloud(local, other):
    expected = {r["fj"]: r for r in local}
    if (len(expected) != EXPECTED or len(local) != EXPECTED or len(other) != EXPECTED
            or set(expected) != {r["fj"] for r in other}):
        raise ValueError("incomplete mesh evidence")
    keys = [("vertices", "vertices_stored"), ("unique_positions", "vertices_merged"),
            ("faces", "faces"), ("index_boundary_edges", "boundary_edges_stored"),
            ("boundary_edges", "boundary_edges_merged"), ("multi_face_edges", "nonmanifold_edges"),
            ("components", "components")]
    for r in other:
        for mine, theirs in keys:
            if int(expected[r["fj"]][mine]) != int(r[theirs]):
                raise ValueError(r["fj"] + " discrepancy in " + mine)
    return len(other) * len(keys)


def reconcile(raw, build, cloud, reference=None):
    original = load(ROOT/"reports/codex/sources.lock.json")
    if any(sha(raw/name) != original[name]["sha256"] for name in FILES):
        raise ValueError("unexpected BodyParts3D release")
    atlas = load(build/"atlas.json")
    with (build/"organs.csv").open(encoding="utf-8-sig", newline="") as f:
        flags = check_labels(atlas, list(csv.DictReader(f)))
    inv = load(build/"body_geometry.json")
    if len(inv) != EXPECTED or inv.keys() != {r["fj"] for r in atlas["items"]}:
        raise ValueError("geometry coverage differs")
    if reference is not None:
        if inv != load(reference/"body_geometry.json") or load(build/"renal_geometry.json") != load(reference/"renal_geometry.json"):
            raise ValueError("relabeling changed a mesh")
        before = load(reference/"atlas.json")["items"]
        for a,b in zip(before, atlas["items"], strict=True):
            if any(v != b[k] for k,v in a.items() if k != "zh" or a["fj"] not in flags):
                raise ValueError("original concept or side changed " + a["fj"])
    extents = {k: [b["bounds"][0][0], b["bounds"][1][0]] for k,b in inv.items()}
    pairs = assess_pairs(atlas["items"], extents)
    verify_exceptions(pairs)
    conflicts = [p for p in pairs if p["result"] != "ordered"]
    witnesses = {}
    with zipfile.ZipFile(raw/ARCHIVE) as z:
        paths = members(z)
        for fj, flag in sorted(flags.items()):
            v, f = read_obj(z.read(paths[fj]).splitlines())
            xs = [a[0] for a in set(v)]
            span = [min(xs), max(xs)]
            if max(abs(x-y) for x,y in zip(span,extents[fj])) > 1e-4:
                raise ValueError("X not preserved " + fj)
            witnesses[fj] = dict(**flag, x_range_mm=span, x_midpoint_mm=sum(span)/2,
                                 unique_positions=len(xs), x_positive=sum(x > 0 for x in xs), faces=len(f))
            extents[fj] = span
    verify_exceptions(assess_pairs(atlas["items"], extents))
    duplicates = trace(build, raw)
    with (ROOT/"reports/codex/topology.csv").open(encoding="utf-8",newline="") as f:
        topology = list(csv.DictReader(f))
    with cloud.open(encoding="utf-8-sig", newline="") as f:
        checks = compare_cloud(topology,list(csv.DictReader(f)))
    if {r["fj"]:int(r["boundary_edges"]) for r in topology if int(r["boundary_edges"])} != {"FJ3553":12}:
        raise ValueError("unreviewed source boundary")
    return {"schema":"healthhub.source-exceptions.v1", "source_sha256":original[ARCHIVE]["sha256"],
            "clinical_use":False, "items":len(inv), "geometry_identical_to_reference":True if reference else None,
            "raw_laterality_check":"FAIL", "metadata_safeguards":"PASS",
            "scope":"Primary concept only. Original labels retained. No anatomical relabeling or repair.",
            "primary_pairs":len(pairs), "primary_exceptions":conflicts,
            "cloud_mesh_table_sha256":sha(cloud), "matching_topology_fields":checks,
            "duplicate_groups":len(duplicates["upstream_duplicates"]), "witnesses":witnesses}


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--raw",type=Path,default=ROOT/"data/raw")
    p.add_argument("--build",type=Path,required=True)
    p.add_argument("--reference",type=Path)
    p.add_argument("--cloud",type=Path,default=ROOT/"reports/claude/results/atlas_body_meshes.csv")
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    result = reconcile(a.raw, a.build, a.cloud, a.reference)
    with a.out.open("x", encoding="utf-8", newline="\n") as f:
        json.dump(result, f, sort_keys=True, ensure_ascii=False, indent=2)
        f.write("\n")
    print("Source flags verified",len(result["witnesses"]), "raw laterality",result["raw_laterality_check"])
