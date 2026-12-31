"""Build four tagged volume test meshes from two published research archives. No network."""
import argparse
from pathlib import Path
import sys

import numpy as np
import scipy
from vtkmodules.vtkCommonCore import vtkVersion

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from hh.atlas import sha
from tools.bundle_ports import SURFACES, PROFILES, inventory, LUMEN, TAG
from research.renal_lumen.ports import load, record, read
from research.renal_lumen.trunks import N, STATIONS
from research.renal_lumen.profiles import read_cycle, replay, FLOW_SHA
from research.renal_lumen.surfaces import require
from research.renal_lumen.volume import search, shape, incidence, check_source, affine_check
from research.renal_lumen.volume_vtk import read_template, export
from research.renal_lumen.trace_transfer import project


def unpack(folder, out):
    receipt = read(LUMEN/"release.json")
    require(receipt["tag"] == TAG, "wrong release")
    sources = {}
    for archive, sub in [(SURFACES, "ports"), (PROFILES, "profiles")]:
        path = folder/archive
        row = receipt["files"][archive]
        require(path.is_file() and not path.is_symlink() and path.stat().st_size == row["bytes"]
                and sha(path) == row["sha256"], "changed archive "+archive)
        target = out/sub
        target.mkdir()
        for key, data in inventory(path):
            require(Path(key).name == key, "unexpected directory")
            with (target/key).open("xb") as stream:
                stream.write(data)
        sources[archive] = row["sha256"]
    return sources


def one_segment(segment, mesh, folder, fields, out):
    name = segment["id"]
    grid, layers, scores = search(mesh[0], segment["axis"], STATIONS, N)
    vol, quality = shape(grid.xyz, grid.cells)
    inc = incidence(grid)
    closed = check_source(grid, mesh, segment)
    ref = segment["proxy"]["signed_volume"]
    require(max(abs(row["volume_mm3"]/ref-1) for row in scores) < 1e-10, "radial volume mismatch")
    checks = affine_check(grid, inc, vol)
    flux = np.zeros(len(grid.zones))
    traces = {}
    for p in segment["ports"]:
        key = p["port_id"]
        path = folder/(key+".vtp")
        require(sha(path) == fields["ports"][key]["sha256"], "wrong trace "+key)
        tag = p["zone"]
        flux[grid.zones == tag], traces[key] = project(grid, tag, p, read_template(path))
    vtk_result, factors = export(out, name, grid, inc, vol, quality, flux, closed)
    require(abs(sum(factors)) < 1e-10 and factors[0] < 0 < factors[1], "unbalanced trace")
    gains = {p["port_id"]: v for p, v in zip(segment["ports"], factors, strict=True)}
    result = dict(id=name, fj=segment["fj"], axis=segment["axis"], layers=layers, trials=scores,
                  points=len(grid.xyz), cells=len(grid.cells), wall_faces=int(np.sum(grid.zones == 0)),
                  cap_faces=int(np.sum(grid.zones != 0)),
                  interior_faces=int(np.sum(inc.neighbor >= 0)//2), surface=closed, vtk=vtk_result,
                  source_volume_mm3=ref, volume_mm3=float(vol.sum()), unit_flow_ml_s=gains,
                  min_shape_q=float(quality.min()), probes=checks, projection=traces)
    return result, gains


def run(assets, out):
    out.mkdir(parents=True)
    sources = unpack(assets, out)
    data, meshes = load(out/"ports")
    fields = read(out/"profiles/profiles.json")
    require(sha(out/"ports/ports.json") == fields["ports_sha256"] == sha(LUMEN/"ports.json")
            and sha(out/"profiles/profiles.json") == sha(LUMEN/"profiles.json")
            and fields["waveform_sha256"] == FLOW_SHA, "incompatible research batches")
    files = out/"meshes"
    files.mkdir()
    segments, gains = [], {}
    for s in data["segments"]:
        row, factors = one_segment(s, meshes[s["id"], "proxy"], out/"profiles", fields, files)
        segments.append(row)
        gains.update(factors)
        print(row["id"], row["layers"], row["cells"], factors, flush=True)
    cycle = read_cycle(ROOT/"examples/renal.csv")
    balance, observed = replay(data, cycle, gains)
    require(len(observed) == 960, "incomplete waveform")
    summary = dict(schema="healthhub.volume-fixture.v1", source=TAG, archives=sources,
                   ports_sha256=fields["ports_sha256"], profiles_sha256=sha(LUMEN/"profiles.json"),
                   waveform_sha256=FLOW_SHA, frame="BP3D-mm", linear_scale=.85,
                   status="Synthetic geometry and planar traces. No lumen measurement or 3D flow solution.",
                   vtk=vtkVersion.GetVTKVersion(), numpy=np.__version__, scipy=scipy.__version__,
                   segments=segments, flux_balance=balance, case_side_steps=len(observed),
                   files={p.name:sha(p) for p in sorted(files.iterdir())})
    record(out/"volumes.json", summary)
    print(sum(r["cells"] for r in segments), "tetrahedra", len(observed), "cycle rows")
    return summary


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--assets", type=Path, required=True, help="Folder with both pinned port archives")
    cli.add_argument("--out", type=Path, required=True, help="A new directory")
    options = cli.parse_args()
    run(options.assets, options.out)
