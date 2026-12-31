"""Match wall-only cut loops to the independent labelled faces of the pinned VMR models."""
from pathlib import Path
import argparse
import json
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.vmr_geometry import MODELS, verify
from research.renal_lumen.vtp import surface, xml
from research.renal_lumen.surfaces import topology, vectors, measure_closed, disk, require


def canonical_faces(f):
    """Allow cyclic relabelling but not winding reversal. Compare global node triples."""
    shift = np.argmin(f,axis=1)
    shifted = f[np.arange(len(f))[:,None],(shift[:,None]+np.arange(3))%3]
    return shifted[np.lexsort(shifted.T[::-1])]


def match_subset(domain, part, number):
    require(np.all(part.face_ids==number), "unexpected ModelFaceID")
    sorted_nodes = np.argsort(domain.node_ids)
    indices = np.searchsorted(domain.node_ids[sorted_nodes],part.node_ids)
    require(np.all(indices < len(domain.points)), "missing node")
    match = sorted_nodes[indices]
    require(np.array_equal(part.node_ids,domain.node_ids[match]) and
            np.array_equal(part.points,domain.points[match]), "node mismatch")
    expected = domain.triangle_ids()[domain.face_ids==number]
    require(np.array_equal(canonical_faces(part.triangle_ids()),canonical_faces(expected)),
            "triangle mismatch or winding reversed")


def check_normals(mesh):
    v = vectors(mesh.points, mesh.triangles)
    u = v/np.linalg.norm(v,axis=1)[:,None]
    require(np.max(np.linalg.norm(u-mesh.normals,axis=1)) < 1e-4, "normal mismatch")


def signed_edges(loop):
    return frozenset(zip(loop, loop[1:]+loop[:1]))


def study(project, folder):
    # The wall check does not consult model labels or cap geometry.
    meta = verify(project, folder)
    base = folder/project
    wall = surface(base/"walls.vtp")
    check_normals(wall)
    wt = topology(wall.triangles,len(wall.points))
    boundaries = {signed_edges(wall.node_ids[loop].tolist()) for loop in wt.boundary}
    require(len(boundaries) == len(wt.boundary), "duplicated boundary")
    # Reveal model metadata only after all wall rings have been recovered.
    labels = xml(base/"faces.mdl",group=True).findall(".//face")
    faces = {v.attrib["name"]:(int(v.attrib["id"]),v.attrib["type"]) for v in labels}
    require(len(faces)==len(labels)==len({v[0] for v in faces.values()}), "duplicate label or face id")
    require({v[1] for v in faces.values()}=={"cap","wall"} and faces["inflow"][1]=="cap" and
            sum(v[1]=="wall" for v in faces.values())==1, "boundary semantics")
    vessel = surface(base/"exterior.vtp")
    check_normals(vessel)
    closed = measure_closed(vessel.points,vessel.triangles)
    require(set(vessel.face_ids)=={n for n,_ in faces.values()}, "incomplete partition")
    match_subset(vessel,wall,faces["wall"][0])
    renal = set(MODELS[project][3])
    require(renal=={name for name in faces if "renal" in name.lower()}, "changed renal labels")
    renal_metrics, inlet, all_metrics = [], None, []
    found = set()
    for name, (face_id,kind) in sorted(faces.items()):
        if kind=="wall":
            continue
        indices, local = np.unique(vessel.triangles[vessel.face_ids==face_id],return_inverse=True)
        points = vessel.points[indices]
        boundary, _, _, _, metrics = disk(points,local.reshape(-1,3))
        key = signed_edges(vessel.node_ids[indices][boundary][::-1].tolist())
        require(key in boundaries and key not in found, "missing or reused wall loop")
        found.add(key)
        all_metrics.append(metrics)
        if name=="inflow":
            inlet = metrics
        if name in renal:
            part = surface(base/(name+".vtp"))
            check_normals(part)
            match_subset(vessel,part,face_id)
            renal_metrics.append(metrics)
    require(boundaries==found and len(renal_metrics)==len(renal), "incomplete cap coverage")
    # Only mathematical summaries leave the local work area. No vertices, directions,
    # segmentations, length scales, demographics or flow data are published.
    def summary(group):
        return {"count":len(group), "triangles":sum(r["triangles"] for r in group),
                "worst_relative_nonplanarity":max(r["relative_nonplanarity"] for r in group),
                "worst_projection_area_deficit":max(r["projection_area_deficit"] for r in group),
                "worst_area_vector_residual":max(r["relative_area_vector_residual"] for r in group),
                "minimum_normal_cosine":min(r["min_normal_cosine"] for r in group)}
    return dict(source=meta["sdr"], external_faces=closed["triangles"], wall_faces=len(wall.triangles),
                area_closure=closed["area_closure"], wall_only_loops=len(boundaries), matched_opposite_cycles=len(found),
                inflow=summary([inlet]), all_caps=summary(all_metrics), renal_caps=summary(renal_metrics),
                repeated_volume_element_ids=len(vessel.element_ids)-len(np.unique(vessel.element_ids)))


def run(folder):
    results = [study(p, folder) for p in MODELS]
    return {"schema":"healthhub.reference-port-benchmark.v1", "clinical_use":False,
            "kind":"Published vascular model mesh annotations, not clinical ground truth",
            "key":"ordered ring of GlobalNodeID with reversed orientation between wall and cap",
            "role_source":"model face names and IDs; no prediction of anatomical identity from geometry",
            "results":results}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    opt=p.parse_args()
    result = run(opt.input)
    with opt.out.open("x",encoding="utf-8",newline="\n") as f:
        json.dump(result,f,indent=2,allow_nan=False,sort_keys=True)
        f.write("\n")
    for r in result["results"]:
        print(r["source"],r["matched_opposite_cycles"],r["renal_caps"]["count"])
