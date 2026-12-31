"""Package the audited mesh and two allocation schemes for a standalone local inspector."""
import argparse
import csv
import json
from pathlib import Path
import sys
import numpy as np
from vtkmodules.util.numpy_support import vtk_to_numpy

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from hh.atlas import sha
from tools.audit_volume import checked_paths, dataset, field, RESULTS, LUMEN
from research.renal_lumen.ports import read
from research.renal_lumen.profiles import read_cycle, CASES, FLOW_SHA
from research.renal_lumen.rings import transport, cross2
from research.renal_lumen.surfaces import require, unit, vectors
from research.renal_lumen.trace_transfer import candidates
from research.renal_lumen.volume_vtk import FIELD, read_template

APP = ROOT/"research/port_review"
PAGE = "HealthHub-Mesh-Review.html"
COLUMNS = ["port", "boundary_face", "owner_tet", "opposite_local_vertex", "area_mm2",
           "intersection_ml_s_at_1", "centroid_ml_s_at_1", "cell_shape_q", "cell_volume_mm3"]


def centroid(source, target, normal, center, speed):
    """Replay the intentionally approximate control in trace_transfer.transfer."""
    basis = transport(normal[None])[0]
    src, dst = [(item-center)@basis.T for item in (source, target)]
    a, b = candidates(src, dst)
    middle = src.mean(axis=1)
    hit = np.ones(len(a), dtype=bool)
    for i in range(3):
        start = dst[b, i]
        hit &= cross2(dst[b, (i+1)%3]-start, middle[a]-start) >= -1e-13
    owner = np.full(len(src), len(dst), dtype=np.int64)
    np.minimum.at(owner, a[hit], b[hit])
    require(owner.max() < len(dst), "unassigned centroid")
    area = cross2(src[:, 1]-src[:, 0], src[:, 2]-src[:, 0])/2
    return np.bincount(owner, weights=area*speed.mean(axis=1)/1000, minlength=len(dst))


def port_rows(surface, volume, folder, segment, port, study, profiles):
    zones = field(surface, "Zone")
    owner = field(surface, "OwnerCellID")
    opp = field(surface, "OppositeLocalVertex")
    face_ids = np.flatnonzero(zones == port["zone"])
    triangles = vtk_to_numpy(surface.GetPolys().GetConnectivityArray()).reshape(-1,3)[face_ids]
    pts = vtk_to_numpy(surface.GetPoints().GetData())
    metric = np.linalg.norm(vectors(pts, triangles), axis=1)
    key = port["port_id"]
    path = folder/(key+".vtp")
    require(sha(path) == profiles["ports"][key]["sha256"] and not path.is_symlink(), "wrong field")
    x, f, v = read_template(path)
    normal, center = unit(np.asarray(port["outward_normal"])), np.asarray(port["centroid_mm"])
    allocated = centroid(x[f], pts[triangles], normal, center, (v@normal)[f])
    actual = field(surface, FIELD)[face_ids]
    mapped = owner[face_ids]
    quality = field(volume, "ShapeQ")[mapped]
    size = field(volume, "Volume_mm3")[mapped]
    report = study["projection"][key]
    half = np.sum(abs(actual-allocated))/2
    require(abs(half-report["centroid_half_l1_relative"]) < 1e-11 and
            abs(actual.sum()-allocated.sum()) < 1e-10 and
            abs(actual.sum()-port["nominal_flux_sign"]) < 1e-10 and
            abs(metric.sum()-port["area_mm2"]) < 1e-9, "changed projection")
    rows = [[int(i), int(t), int(local), float(a), float(q), float(w), float(quality), float(vol)]
            for i,t,local,a,q,w,quality,vol in
            zip(face_ids,mapped,opp[face_ids],metric,actual,allocated,quality,size,strict=True)]
    uid, local = np.unique(triangles, return_inverse=True)
    basis = transport(np.array([segment["axis"]]))[0]
    uv = ((pts[uid]-center)@basis.T).round(8)
    return dict(label=key, area=port["area_mm2"], normal=normal.tolist(), center=center.tolist(),
                axes=basis.tolist(), uv=uv.tolist(), triangles=local.reshape(-1,3).tolist(),
                rows=rows, half=float(half), sign=port["nominal_flux_sign"])


def build_data(build):
    meshes = build/"meshes"
    trusted = read(RESULTS/"volumes.json")
    checked_paths(meshes, trusted)
    require(sha(build/"profiles/profiles.json") == trusted["profiles_sha256"] and
            sha(build/"ports/ports.json") == trusted["ports_sha256"], "wrong profiles or ports")
    meta = read(build/"ports/ports.json")
    profiles = read(build/"profiles/profiles.json")
    signals = read_cycle(ROOT/"examples/renal.csv")
    info = {}
    for segment, study in zip(meta["segments"], trusted["segments"], strict=True):
        key = segment["id"]
        require(key == study["id"], "segment order")
        surface = dataset(meshes/(key+"-boundary.vtp"))
        volume = dataset(meshes/(key+".vtu"))
        ports = [port_rows(surface,volume,build/"profiles",segment,p,study,profiles)
                 for p in segment["ports"]]
        # Display t=0 using the last sample, then steps 1..239.
        column = 0 if key.endswith("A") else 1
        waves = [np.roll(signals[case, key[0]][:, column], 1).tolist() for case in CASES]
        info[key] = dict(fj=study["fj"], cells=study["cells"], best=study["layers"],
                         scores=[r["min_mean_ratio"] for r in study["trials"]],
                         angle=study["vtk"]["min_interior_deg"], body=study["volume_mm3"],
                         waves=waves, ports=ports)
    return dict(schema="healthhub.mesh-inspector.v1", summary=sha(RESULTS/"volumes.json"),
                cases=CASES, flow=FLOW_SHA, columns=COLUMNS, data=info)


def render(data, output):
    output.mkdir(parents=True)
    payload = json.dumps(data, separators=(",",":"), ensure_ascii=False, allow_nan=False)
    require("<" not in payload and "__" not in payload, "invalid data marker")
    page = (APP/"mesh-template.html").read_text(encoding="utf-8")
    for token, value in (("__CSS__", (APP/"mesh-style.css").read_text(encoding="utf-8")),
                         ("__JS__", (APP/"mesh-app.js").read_text(encoding="utf-8")),
                         ("__DATA__",payload)):
        require(page.count(token) == 1, "template placeholder")
        page = page.replace(token, value.rstrip())
    require(page.lower().count("<script") == 2 and page.lower().count("</script>") == 2,
            "unexpected script content")
    with (output/PAGE).open("x",encoding="utf-8",newline="\n") as file:
        file.write(page)
    with (output/"face-flux.csv").open("x",encoding="ascii",newline="") as file:
        writer = csv.writer(file,lineterminator="\n")
        writer.writerow(COLUMNS)
        for s in data["data"].values():
            for p in s["ports"]:
                writer.writerows([[p["label"],*r] for r in p["rows"]])
    print(sha(output/PAGE), sha(output/"face-flux.csv"))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--build", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    render(build_data(args.build), args.out)
