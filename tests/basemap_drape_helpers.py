from typing import TYPE_CHECKING

from vtkmodules.vtkCommonCore import vtkFloatArray
from vtkmodules.vtkFiltersSources import vtkPlaneSource

if TYPE_CHECKING:
    from vtkmodules.vtkCommonDataModel import vtkPolyData


def plane_polydata(
    origin: tuple[float, float, float],
    point1: tuple[float, float, float],
    point2: tuple[float, float, float],
    resolution: int = 1,
) -> vtkPolyData:
    plane = vtkPlaneSource()
    plane.SetOrigin(origin)
    plane.SetPoint1(point1)
    plane.SetPoint2(point2)
    plane.SetResolution(resolution, resolution)
    plane.Update()
    return plane.GetOutput()


def horizontal_plane(z: float) -> vtkPolyData:
    return plane_polydata((0, 0, z), (10, 0, z), (0, 10, z))


def wall_plane(z_top: float) -> vtkPolyData:
    return plane_polydata((0, 0, z_top - 10), (10, 0, z_top - 10), (0, 0, z_top))


def basemap_plane(z: float = 0.0) -> vtkPolyData:
    basemap = plane_polydata((-10, -10, z), (30, -10, z), (-10, 30, z), resolution=4)
    uv = vtkFloatArray()
    uv.SetName("basemap_uv")
    uv.SetNumberOfComponents(2)
    for index in range(basemap.GetNumberOfPoints()):
        x, y, _ = basemap.GetPoint(index)
        uv.InsertNextTuple2((x + 10) / 40, (y + 10) / 40)
    basemap.GetPointData().AddArray(uv)
    return basemap
