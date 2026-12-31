"""Cross-version, no re-export: probe metrics, compare the prism and optional reviewed VTUs."""
import argparse
import json
from pathlib import Path
import platform
import sys
import tempfile
from types import SimpleNamespace
import zipfile

import numpy as np
from vtkmodules.util.numpy_support import vtk_to_numpy

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from hh.atlas import sha
from research.renal_lumen.verdict_mean import (CALIBRATION, UnsupportedConvention, compare_ratio,
                                              measure, probe)
from research.renal_lumen.volume import fill, shape, dihedrals
from research.renal_lumen.volume_vtk import encode
from tools.audit_volume import dataset, field, RESULTS


def evaluate(ds, convention, *, fixture=False):
    points = vtk_to_numpy(ds.GetPoints().GetData())
    cells = vtk_to_numpy(ds.GetCells().GetConnectivityArray()).reshape(-1, 4)
    v, q = shape(points, cells)
    _, _, angles, _ = dihedrals(SimpleNamespace(xyz=points, cells=cells))
    vol, mean, angle = (measure(ds, name) for name in ("Volume", "MeanRatio", "MinAngle"))
    index = int(np.argmax(abs(mean-q) + abs(mean-q**1.5)))
    row = dict(cells=len(v), max_rel_V=float(abs(vol/v-1).max()),
               max_abs_angle_deg=float(abs(angle-angles).max()),
               max_abs_Q=float(abs(mean-q).max()), max_abs_power=float(abs(mean-q**1.5).max()),
               sample=dict(cell=index, raw=float(mean[index]), q=float(q[index]),
                           power=float(q[index]**1.5)))
    if fixture:
        row.update(raw_mean=mean.tolist(), q=q.tolist())
    elif not np.array_equal(field(ds, "ShapeQ"), q):
        # Published field reproducibility on other platforms is numerical.
        if not np.all(abs(field(ds, "ShapeQ")-q) < 1e-10):
            raise ValueError("ShapeQ differs")
    row["selected_error"] = compare_ratio(mean, q, convention)
    if not (row["max_rel_V"] < 1e-10 and row["max_abs_angle_deg"] < 1e-8 and vol.min() > 0):
        raise ValueError("volume or angle mismatch")
    return row


def run(archive=None):
    from tests.test_volume import prism
    result = probe(encode)
    mode = result["convention"]
    result.update(python=platform.python_version(), system=platform.system(), numpy=np.__version__,
                  calibration_inputs=CALIBRATION, meshes={})
    g = fill(prism(), [0, 0, 1], 3, 12, 3)
    grid = encode(g.xyz, g.cells, {"i": np.arange(len(g.cells))}, {"j": np.arange(len(g.xyz))})
    result["fixture"] = evaluate(grid, mode, fixture=True)
    if archive:
        expected = json.loads((RESULTS/"release.json").read_text("utf-8"))
        if sha(archive) != expected["files"]["HealthHub-Tetrahedra.zip"]["sha256"]:
            raise ValueError("unreviewed input")
        result["archive_sha256"] = sha(archive)
        with zipfile.ZipFile(archive) as z, tempfile.TemporaryDirectory() as folder:
            for name in ("LRA", "LRV", "RRA", "RRV"):
                path = Path(folder)/(name+".vtu")
                path.write_bytes(z.read(path.name))
                result["meshes"][name] = evaluate(dataset(path), mode)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    try:
        data = dict(status="PASS", **run(args.archive))
    except UnsupportedConvention as exc:
        data = dict(status="UNSUPPORTED", **exc.report)
    with args.out.open("x", encoding="utf-8", newline="\n") as handle:
        json.dump(data, handle, indent=2, allow_nan=False, sort_keys=True)
        handle.write("\n")
    print(data["vtk"], data["convention"], data["status"])
    sys.exit(0 if data["status"] == "PASS" else 1)
