"""Determine the installed four-node MeanRatio convention before inspecting a mesh."""
import json
import math

import numpy as np
from vtkmodules.vtkCommonCore import vtkVersion
from vtkmodules.vtkFiltersVerdict import vtkMeshQuality
from vtkmodules.util.numpy_support import vtk_to_numpy

# Frozen, non-regular, positive, exact dyadic coordinates. V and sum(edge**2)
# calculated algebraically, independent of the mesh generator and VTK.
CALIBRATION = (
    (((0, 0, 0), (2, 0, 0), (0, 1, 0), (0, 0, .5)), 1/6, 15.75),
    (((0, 0, 0), (1, 0, 0), (.25, 2, 0), (-.5, .5, 1.5)), .5, 22.1875),
)
TOL = 1e-10


def measure(dataset, name):
    quality = vtkMeshQuality()
    quality.SetInputData(dataset)
    getattr(quality, "SetTetQualityMeasureTo" + name)()
    quality.Update()
    values = quality.GetOutput().GetCellData().GetArray("Quality")
    if values is None or values.GetNumberOfTuples() != dataset.GetNumberOfCells():
        raise ValueError("missing VTK metric " + name)
    return vtk_to_numpy(values).copy()


class UnsupportedConvention(ValueError):
    def __init__(self, report):
        self.report = report
        super().__init__("unsupported VTK MeanRatio " + json.dumps(report, allow_nan=False))


def classify(version, raw):
    rows = []
    for value, (_, volume, sum_sq) in zip(raw, CALIBRATION, strict=True):
        q = 12*(3*volume)**(2/3)/sum_sq
        power = 6*math.sqrt(2)*volume/(sum_sq/6)**1.5
        finite = math.isfinite(value)
        rows.append(dict(raw=float(value) if finite else str(value), q=q, power=power,
                         abs_q=float(abs(value-q)) if finite else None,
                         abs_power=float(abs(value-power)) if finite else None))
    report = dict(vtk=version, probes=rows, tolerance=TOL, convention="unsupported")
    matches = [[key for key in ("q", "power") if row["abs_"+key] is not None
                and row["abs_"+key] < TOL] for row in rows]
    if len(matches[0]) != 1 or matches[1] != matches[0]:
        raise UnsupportedConvention(report)
    report["convention"] = matches[0][0]
    return report


def probe(encode):
    points = np.array([r[0] for r in CALIBRATION], float).reshape(-1, 3)
    dataset = encode(points, np.arange(8).reshape(2, 4), {"i": np.arange(2)}, {"j": np.arange(8)})
    return classify(vtkVersion.GetVTKVersion(), measure(dataset, "MeanRatio"))


def compare_ratio(raw, q, convention):
    if convention not in ("q", "power"):
        raise ValueError("unsupported VTK MeanRatio")
    if raw.shape != q.shape or not np.all(np.isfinite(raw) & (q > 0) & (q <= 1+1e-12)):
        raise ValueError("invalid MeanRatio inputs")
    expected = q if convention == "q" else q**1.5
    delta = float(np.max(abs(raw-expected)))
    if not delta < TOL:
        raise ValueError(f"independent quality check: VTK {vtkVersion.GetVTKVersion()} "
                         f"MeanRatio {convention} maximum difference {delta!r}")
    return delta
