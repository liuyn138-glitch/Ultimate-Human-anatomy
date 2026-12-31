"""Third-party check of lumen.py: centrelines and radii from VMTK.

    python validation/crosscheck_vmtk.py --ct build/claude/ct --courses build/claude/r4-01/courses.json --out build/claude/vmtk-01

VMTK (Vascular Modeling Toolkit) builds the Voronoi diagram of the lumen surface.
The surface is the level half-way between blood and wall, extracted by VTK's
marching cubes after smoothing the voxels by 0.6 mm; without smoothing, noise
leaves pits in the lumen that push the inscribed sphere aside. The distances
without smoothing are reported as well. Only the end points and a 7 mm corridor
around the vessel are taken over from lumen.py. VMTK reports the radius of the
largest inscribed sphere, which is compared with the area-equivalent radius of
the same level. Exit status: 0 passed, 1 failed, 2 output exists, 3 tool or data
missing. Needs vmtk (PyPI), NumPy and SciPy.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from check import FAIL, PASS, prepare_output, write_json
from dataset import InputError


def surface(image: np.ndarray, spacing: np.ndarray, origin: np.ndarray, level: float, inside: np.ndarray):
    """Closed triangle surface of the piece that contains the point inside; VTK axes are x, y, z."""
    import vtk
    from vtk.util.numpy_support import numpy_to_vtk

    grid = vtk.vtkImageData()
    grid.SetDimensions(*image.shape[::-1])
    grid.SetSpacing(*spacing[::-1])
    grid.SetOrigin(*origin[::-1])
    grid.GetPointData().SetScalars(numpy_to_vtk(image.astype(np.float32).ravel(), deep=True))
    cubes = vtk.vtkMarchingCubes()
    cubes.SetInputData(grid)
    cubes.SetValue(0, level)
    pick = vtk.vtkPolyDataConnectivityFilter()
    pick.SetInputConnection(cubes.GetOutputPort())
    pick.SetExtractionModeToClosestPointRegion()
    pick.SetClosestPoint(*inside[::-1])
    clean = vtk.vtkCleanPolyData()
    clean.SetInputConnection(pick.GetOutputPort())
    clean.Update()
    return clean.GetOutput()


def centreline(mesh, start: np.ndarray, end: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    import vtk
    from vmtk import vtkvmtk
    from vtk.util.numpy_support import vtk_to_numpy

    find = vtk.vtkPointLocator()
    find.SetDataSet(mesh)
    find.BuildLocator()
    ids = []
    for p in (start, end):
        one = vtk.vtkIdList()
        one.InsertNextId(find.FindClosestPoint(*p[::-1]))
        ids.append(one)
    f = vtkvmtk.vtkvmtkPolyDataCenterlines()
    f.SetInputData(mesh)
    f.SetSourceSeedIds(ids[0])
    f.SetTargetSeedIds(ids[1])
    f.SetRadiusArrayName("Radius")
    f.SetCostFunction("1/R")
    f.SetFlipNormals(0)
    f.SetAppendEndPointsToCenterlines(0)
    f.SetSimplifyVoronoi(0)
    f.SetCenterlineResampling(1)
    f.SetResamplingStepLength(0.5)
    f.Update()
    line = f.GetOutput()
    return vtk_to_numpy(line.GetPoints().GetData())[:, ::-1].astype(float), vtk_to_numpy(line.GetPointData().GetArray("Radius")).astype(float)


def compare(job: tuple[Path, str, dict]) -> dict:
    from scipy.ndimage import gaussian_filter
    from scipy.spatial import cKDTree

    from lumen import WALL_HU, Volume

    folder, case, vessel = job
    main = vessel["main"]
    rows = main["rows"][main["first"]:main["last"]]
    p = np.array([r["position"] for r in rows])
    v, origin = Volume.load(folder / f"{case}_arterial.npy").box(p.min(0) - 10, p.max(0) + 10)
    index = np.stack(np.meshgrid(*[np.arange(n) for n in v.data.shape], indexing="ij"), axis=-1) * v.spacing + origin
    away = cKDTree(p).query(index.reshape(-1, 3))[0].reshape(v.data.shape)
    fine = np.arange(0, len(p) - 1, 0.05)  # distance to the course, not to its stations one millimetre apart
    course = cKDTree(np.stack([np.interp(fine, np.arange(len(p)), c) for c in p.T], axis=1))
    without = math.nan
    for smooth in (0.0, 0.6):
        image = np.where(away < 7, gaussian_filter(v.data, smooth / v.spacing), -100)
        image[[0, -1]] = image[:, [0, -1]] = image[:, :, [0, -1]] = -100
        mesh = surface(image, v.spacing, origin, 0.5 * (main["blood"] + WALL_HU), p[len(p) // 2])
        line, radius = centreline(mesh, p[0], p[-1])
        near = cKDTree(p).query(line)[1]
        use = (near >= 3) & (near < len(p) - 3)
        distance = course.query(line)[0]
        if not smooth:
            without = float(distance[use].mean())
    own = np.array([[r["threshold"], r["fit"]] for r in rows])[near[use]]
    return {"case": case, "vessel": vessel["vessel"], "points": int(use.sum()), "mean_distance_mm": float(distance[use].mean()), "largest_distance_mm": float(distance[use].max()), "mean_distance_without_smoothing_mm": without,
            "inscribed_mm": float(radius[use].mean()), "same_level_mm": float(np.nanmean(own[:, 0])), "fit_mm": float(np.nanmean(own[:, 1]))}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for name in ("--ct", "--courses", "--out"):
        parser.add_argument(name, type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        import vmtk  # noqa: F401
    except ImportError:
        print("BLOCKED_TOOL: vmtk is not installed", file=sys.stderr)
        return 3
    if not args.courses.is_file():
        print("BLOCKED_ASSET: courses.json not found", file=sys.stderr)
        return 3
    try:
        prepare_output(args.out)
    except InputError as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2
    people = json.loads(args.courses.read_text(encoding="utf-8"))
    with ProcessPoolExecutor(4) as pool:
        rows = list(pool.map(compare, [(args.ct, p["case"], v) for p in people for v in p["vessels"]]))
    a, b = (np.array([r[k] for r in rows]) for k in ("inscribed_mm", "same_level_mm"))
    agreement = float(np.corrcoef(a, b)[0, 1])
    ok = all(r["mean_distance_mm"] < 0.5 for r in rows) and agreement > 0.9
    write_json(args.out / "vmtk.json", {"schema": "healthhub.claude.vmtk.v1", "verdict": PASS if ok else FAIL, "rule": "每条血管的中心线平均距离小于 0.5 mm；内切球半径与同一亮度面的等面积半径按血管比较，相关系数大于 0.9",
                                        "correlation": agreement, "inscribed_minus_same_level_mm": [float((a - b).mean()), float((a - b).std(ddof=1))], "rows": rows})
    for r in rows:
        print(f"{r['case']:13} {r['vessel']:15} distance {r['mean_distance_mm']:.2f} (max {r['largest_distance_mm']:.2f}, unsmoothed {r['mean_distance_without_smoothing_mm']:.2f}) mm, inscribed {r['inscribed_mm']:.2f}, same level {r['same_level_mm']:.2f} mm")
    print(f"{PASS if ok else FAIL} correlation {agreement:.3f}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
