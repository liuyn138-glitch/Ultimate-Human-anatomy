"""Reopen pinned test meshes, check adjacency, repeat the planar transfer another way."""
import argparse
from pathlib import Path
import sys

import numpy as np
from vtkmodules.util.numpy_support import vtk_to_numpy
from vtkmodules.vtkIOXML import vtkXMLPolyDataReader, vtkXMLUnstructuredGridReader

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from hh.atlas import sha
from research.renal_lumen.ports import load, read, record
from research.renal_lumen.surfaces import require
from research.renal_lumen.trunks import TARGETS
from research.renal_lumen.trace_audit import face_check
from research.renal_lumen.volume_vtk import read_template, FIELD
from tools.volume_study import unpack, LUMEN

RESULTS = LUMEN/"volume"
NAMES = {name+ext for name in TARGETS for ext in (".vtu", "-boundary.vtp")}


def checked_paths(folder, trusted):
    files = trusted["files"]
    require(set(files) == NAMES and {p.name for p in folder.iterdir()} == NAMES, "wrong mesh set")
    for name, digest in files.items():
        p = folder/name
        require(p.is_file() and not p.is_symlink() and sha(p) == digest, "file digest "+name)


def dataset(path):
    reader = vtkXMLUnstructuredGridReader() if path.suffix == ".vtu" else vtkXMLPolyDataReader()
    reader.SetFileName(str(path))
    reader.Update()
    require(reader.GetErrorCode() == 0, "VTK read error")
    return reader.GetOutput()


def field(ds, name, point=False):
    raw = (ds.GetPointData() if point else ds.GetCellData()).GetArray(name)
    require(raw is not None, "missing "+name)
    return vtk_to_numpy(raw)


def check_topology(vol, surface, original):
    coords = vtk_to_numpy(vol.GetPoints().GetData())
    t = vtk_to_numpy(vol.GetCells().GetConnectivityArray()).reshape(-1, 4)
    xyz = coords[t]
    volume = np.linalg.det(xyz[:, 1:]-xyz[:, :1])/6
    diff = float(np.max(abs(volume/field(vol, "Volume_mm3")-1)))
    require(volume.min() > 0 and diff < 1e-10, "cell determinant")
    faces = field(vol, "BoundaryFaceID")
    neighbors = field(vol, "NeighborCellID")
    zone = field(vol, "BoundaryZone")
    require(faces.shape == neighbors.shape == zone.shape == t.shape and
            np.array_equal(faces == -1, neighbors >= 0) and
            np.array_equal(neighbors == -1, faces >= 0) and
            np.array_equal(zone == -1, faces < 0), "invalid neighbor flags")
    # Identify each face by sorting the three node indices.
    # Use exact integer triple equality below, not floating coordinates.
    triples = np.sort(t[:, [[1,2,3],[0,2,3],[0,1,3],[0,1,2]]], axis=2)
    i, j = np.nonzero(neighbors >= 0)
    other = neighbors[i, j]
    require(np.all(other < len(t)) and np.all(other != i), "invalid neighbor")
    matches = neighbors[other] == i[:, None]
    require(np.all(matches.sum(axis=1) == 1), "nonreciprocal adjacency")
    peer = np.argmax(matches, axis=1)
    require(np.array_equal(triples[i, j], triples[other, peer]), "neighbors do not share a face")
    owners = field(surface, "OwnerCellID")
    opp = field(surface, "OppositeLocalVertex")
    zones = field(surface, "Zone")
    w = field(surface, "VolumePointID", True)
    b = w[vtk_to_numpy(surface.GetPolys().GetConnectivityArray()).reshape(-1, 3)]
    require(np.array_equal(coords[w], vtk_to_numpy(surface.GetPoints().GetData())) and
            np.array_equal(np.sort(faces[faces >= 0]), np.arange(len(b))) and
            np.array_equal(faces[owners, opp], np.arange(len(b))) and
            np.array_equal(zone[owners, opp], zones) and
            np.array_equal(triples[owners, opp], np.sort(b, axis=1)), "incorrect owner, zone or vertices")
    p, q, r = coords[b].transpose(1, 0, 2)
    n = np.cross(q-p, r-p)
    require(np.all(np.sum((coords[t[owners, opp]]-p)*n, axis=1) < 0), "inward boundary")
    src, f, tag, _ = original
    ids = field(vol, "ProxyPointID", True)
    wall_ids = field(surface, "ProxyWallFaceID")
    require(np.array_equal(ids[w], field(surface, "ProxyPointID", True)) and
            np.array_equal(coords[ids >= 0], src[ids[ids >= 0]]) and
            np.array_equal(np.sort(ids[ids >= 0]), np.arange(len(src))) and
            np.array_equal(wall_ids[zones == 0], np.flatnonzero(tag == 0)) and
            np.all(wall_ids[zones != 0] == -1) and
            np.array_equal(ids[b[zones == 0]], f[tag == 0]), "wall source differs")
    require(len(i)%2 == 0 and len(i)+len(b) == 4*len(t), "face count")
    report = dict(cells=len(t), interior_faces=len(i)//2, exterior_faces=len(b),
                  max_volume_diff_relative=diff, summed_volume_mm3=float(volume.sum()))
    return report, coords[b], zones, field(surface, FIELD)


def review(folder, assets, out):
    trusted = read(RESULTS/"volumes.json")
    checked_paths(folder, trusted)
    out.mkdir(parents=True)
    sources = unpack(assets, out)
    require(sources == trusted["archives"], "wrong upstream")
    meta, surfaces = load(out/"ports")
    profiles = read(out/"profiles/profiles.json")
    records = []
    for s in meta["segments"]:
        name = s["id"]
        v = dataset(folder/(name+".vtu"))
        b = dataset(folder/(name+"-boundary.vtp"))
        report, tri, zones, flux = check_topology(v, b, surfaces[name, "proxy"])
        require(abs(report["summed_volume_mm3"]/s["proxy"]["signed_volume"]-1) < 1e-10 and
                set(zones.tolist()) == {0, 1, 2} and np.all(flux[zones == 0] == 0),
                "volume or wall flux")
        rows = {}
        for port in s["ports"]:
            key = port["port_id"]
            mask = zones == port["zone"]
            template = out/"profiles"/(key+".vtp")
            require(sha(template) == profiles["ports"][key]["sha256"] and
                    np.all(flux[mask]*port["nominal_flux_sign"] > 0) and
                    abs(flux[mask].sum()-port["nominal_flux_sign"]) < 1.e-10, "template or sign")
            x, f, u = read_template(template)
            rows[key] = face_check(x[f], tri[mask], u[f], port["outward_normal"], flux[mask])
        records.append(dict(id=name, topology=report, port_checks=rows))
        print(name, report["cells"], max(q["max_face_diff_ml_s"] for q in rows.values()), flush=True)
    obj = dict(schema="healthhub.volume-audit.v1", source_sha256=sha(RESULTS/"volumes.json"),
               segments=records)
    checked_paths(folder, trusted)
    record(out/"audit.json", obj)
    return obj


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--meshes", type=Path, required=True)
    cli.add_argument("--assets", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    review(args.meshes, args.assets, args.out)
