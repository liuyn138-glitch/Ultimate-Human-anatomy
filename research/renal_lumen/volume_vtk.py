"""VTU + VTP exchange and independent VTK filters for geometric test volumes."""
from pathlib import Path

import numpy as np
from vtkmodules.vtkCommonCore import vtkPoints
from vtkmodules.vtkCommonDataModel import vtkCellArray, vtkUnstructuredGrid, vtkPolyData, VTK_TETRA
from vtkmodules.vtkFiltersGeometry import vtkDataSetSurfaceFilter
from vtkmodules.vtkFiltersVerdict import vtkMeshQuality
from vtkmodules.vtkFiltersCore import vtkMassProperties
from vtkmodules.vtkIOXML import (vtkXMLUnstructuredGridWriter, vtkXMLPolyDataWriter,
                                  vtkXMLUnstructuredGridReader, vtkXMLPolyDataReader)
from vtkmodules.util.numpy_support import numpy_to_vtk, numpy_to_vtkIdTypeArray, vtk_to_numpy

from .surfaces import require
from .volume import keys, winding, dihedrals


FIELD = "SignedFlux_mL_s_at_1mL_s"


def read_template(path):
    reader = vtkXMLPolyDataReader()
    reader.SetFileName(str(path))
    reader.Update()
    poly = reader.GetOutput()
    require(reader.GetErrorCode() == 0 and poly.GetNumberOfCells() == 98304
            and poly.GetNumberOfPoints() == 50689, "template size")
    x = vtk_to_numpy(poly.GetPoints().GetData()).copy()
    f = vtk_to_numpy(poly.GetPolys().GetConnectivityArray()).reshape(-1, 3).copy()
    vel = vtk_to_numpy(poly.GetPointData().GetArray("TemplateVelocity_mm_s_at_1mL_s")).copy()
    return x, f, vel


def encode(x, f, attributes, point_data):
    v = vtkPoints()
    v.SetData(numpy_to_vtk(x, deep=True))
    cells = vtkCellArray()
    offsets = np.arange(len(f)+1, dtype=np.int64)*f.shape[1]
    cells.SetData(numpy_to_vtkIdTypeArray(offsets, deep=True),
                  numpy_to_vtkIdTypeArray(f.ravel().astype(np.int64), deep=True))
    if f.shape[1] == 4:
        dataset = vtkUnstructuredGrid()
        dataset.SetCells(VTK_TETRA, cells)
    else:
        require(f.shape[1] == 3, "unknown cell type")
        dataset = vtkPolyData()
        dataset.SetPolys(cells)
    dataset.SetPoints(v)
    for target, values in ((dataset.GetCellData(), attributes), (dataset.GetPointData(), point_data)):
        for name, field in values.items():
            data = numpy_to_vtk(np.ascontiguousarray(field), deep=True)
            data.SetName(name)
            target.AddArray(data)
        target.SetActiveScalars(next(iter(values)))
    return dataset


def write(path, dataset):
    require(not path.exists(), "export would overwrite a file")
    w = vtkXMLUnstructuredGridWriter() if path.suffix == ".vtu" else vtkXMLPolyDataWriter()
    w.SetFileName(str(path))
    w.SetDataModeToAppended()
    w.SetCompressorTypeToZLib()
    w.SetInputData(dataset)
    require(w.Write() == 1 and w.GetErrorCode() == 0, "VTK export")


def reopen(path, x, f, attributes, point_data):
    volume = path.suffix == ".vtu"
    r = vtkXMLUnstructuredGridReader() if volume else vtkXMLPolyDataReader()
    r.SetFileName(str(path))
    r.Update()
    ds = r.GetOutput()
    require(r.GetErrorCode() == 0 and ds.GetNumberOfCells() == len(f) and
            np.array_equal(vtk_to_numpy(ds.GetPoints().GetData()), x), "VTK size/coordinates")
    if volume:
        require(np.all(vtk_to_numpy(ds.GetCellTypesArray()) == VTK_TETRA), "cell type")
    c = ds.GetCells() if volume else ds.GetPolys()
    require(np.array_equal(vtk_to_numpy(c.GetConnectivityArray()), f.ravel()) and
            np.array_equal(vtk_to_numpy(c.GetOffsetsArray()), np.arange(len(f)+1)*f.shape[1]),
            "connectivity or offsets changed")
    for group, values in ((ds.GetCellData(), attributes), (ds.GetPointData(), point_data)):
        require(group.GetNumberOfArrays() == len(values), "attribute count")
        for key, field in values.items():
            actual = group.GetArray(key)
            require(actual is not None and np.array_equal(vtk_to_numpy(actual), field),
                    "readback field changed: "+key)
    return ds


def extract(ds, expected, owners):
    """Reconstruct the exterior from the volume using VTK's incidence machinery."""
    s = vtkDataSetSurfaceFilter()
    s.PassThroughCellIdsOn()
    s.PassThroughPointIdsOn()
    s.SetOriginalPointIdsName("PointMap")
    s.SetOriginalCellIdsName("TetMap")
    s.SetInputData(ds)
    s.Update()
    poly = s.GetOutput()
    n = ds.GetNumberOfPoints()
    require(poly.GetNumberOfPolys() == len(expected), "VTK boundary count")
    ids = vtk_to_numpy(poly.GetPointData().GetArray("PointMap"))
    cells = vtk_to_numpy(poly.GetCellData().GetArray("TetMap"))
    actual = ids[vtk_to_numpy(poly.GetPolys().GetConnectivityArray()).reshape(-1, 3)]
    a, b = keys(actual, n), keys(expected, n)
    idx = np.argsort(a)[np.argsort(np.argsort(b))]
    require(np.array_equal(a[idx], b) and np.array_equal(winding(actual[idx]), winding(expected))
            and np.array_equal(cells[idx], owners), "VTK boundary, winding or cell provenance")
    mass = vtkMassProperties()
    mass.SetInputData(poly)
    mass.Update()
    return mass.GetVolume(), mass.GetSurfaceArea()


def check_grid(ds, grid, owners, vol, q, closed):
    value, area = extract(ds, grid.expected, owners)

    def measure(setter):
        quality = vtkMeshQuality()
        quality.SetInputData(ds)
        getattr(quality, "SetTetQualityMeasureTo"+setter)()
        quality.Update()
        return vtk_to_numpy(quality.GetOutput().GetCellData().GetArray("Quality")).copy()

    measured = measure("Volume")
    ratio = measure("MeanRatio")
    angle = measure("MinAngle")
    delta_v = float(np.max(abs(measured/vol-1)))
    # VTK's four-node MeanRatio equals the 3/2 power of our shape metric.
    delta_q = float(np.max(abs(ratio-q**1.5)))
    low, high, verdict, angle_error = dihedrals(grid)
    delta_a = float(np.max(abs(angle-verdict)))
    require(measured.min() > 0 and delta_v < 1e-10 and delta_q < 1e-10 and delta_a < 1e-8,
            "independent quality check")
    require(abs(value/vol.sum()-1) < 1e-9 and abs(area/closed["surface_area"]-1) < 1e-9,
            "VTK exterior area or volume")
    return dict(surface_volume_mm3=float(value), surface_area_mm2=float(area),
                volume_mm3=float(measured.sum()), verdict_min_angle_deg=float(angle.min()),
                min_interior_deg=float(low.min()), max_interior_deg=float(high.max()),
                verdict_min_angle_max_error_deg=delta_a, interior_cross_check_deg=angle_error,
                minima_different_over_1e_8_deg=int(np.count_nonzero(abs(angle-low) > 1e-8)),
                max_minimum_difference_deg=float(np.max(abs(angle-low))),
                max_cell_volume_relative=delta_v, max_converted_mean_ratio_difference=delta_q,
                boundary_owner_and_winding_checked=len(owners))


def arrays(grid, inc, vol, q, flux):
    used, mapped = np.unique(grid.expected, return_inverse=True)
    volume = (grid.xyz, grid.cells,
              dict(ShapeQ=q, Volume_mm3=vol, NeighborCellID=inc.neighbor,
                   BoundaryFaceID=inc.boundary, BoundaryZone=inc.zone),
              dict(ProxyPointID=grid.point_ids))
    boundary = (grid.xyz[used], mapped.reshape(-1, 3),
                {"Zone":grid.zones, "OwnerCellID":inc.owner, "OppositeLocalVertex":inc.opposite,
                 "ProxyWallFaceID":grid.wall_ids, FIELD:flux},
                dict(VolumePointID=used, ProxyPointID=grid.point_ids[used]))
    return volume, boundary


def export(folder, name, grid, inc, vol, q, flux, closed):
    folder = Path(folder)
    vt = folder/(name+".vtu")
    bp = folder/(name+"-boundary.vtp")
    v, b = arrays(grid, inc, vol, q, flux)
    write(vt, encode(*v))
    write(bp, encode(*b))
    reopened = reopen(vt, *v)
    boundary = reopen(bp, *b)
    details = check_grid(reopened, grid, inc.owner, vol, q, closed)
    zones = vtk_to_numpy(boundary.GetCellData().GetArray("Zone"))
    flow = vtk_to_numpy(boundary.GetCellData().GetArray(FIELD))
    require(np.all(flow[zones == 0] == 0), "wall scalar changed")
    return details, [float(flow[zones == tag].sum()) for tag in (1, 2)]
