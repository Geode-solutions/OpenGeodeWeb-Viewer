"""A map draped on reliefs at different heights, over a horizon, seen from above."""

from __future__ import annotations

# Standard library imports
from typing import TYPE_CHECKING, cast
from unittest.mock import Mock

# Third party imports
import numpy as np
from vtkmodules.util.numpy_support import numpy_to_vtk, vtk_to_numpy
from vtkmodules.vtkCommonDataModel import vtkCompositeDataSet, vtkMultiBlockDataSet, vtkPolyData
from vtkmodules.vtkIOXML import (
    vtkXMLMultiBlockDataReader,
    vtkXMLMultiBlockDataWriter,
    vtkXMLPolyDataReader,
    vtkXMLPolyDataWriter,
)
from vtkmodules.vtkRenderingCore import vtkCellPicker, vtkPropPicker, vtkWindowToImageFilter
from vtkmodules.vtkWebCore import vtkWebApplication

# Local application imports
from opengeodeweb_viewer.basemap_pipeline import compose
from opengeodeweb_viewer.rpc.generic.generic_protocols import VtkGenericView
from opengeodeweb_viewer.rpc.generic.schemas import DisplayCRS
from opengeodeweb_viewer.rpc.mesh.schemas import MapState
from opengeodeweb_viewer.rpc.model.model_protocols import VtkModelView
from opengeodeweb_viewer.rpc.model.surfaces.schemas.color import Color, ColorMode
from opengeodeweb_viewer.schema_types import ColorRGBA
from opengeodeweb_viewer.viewer import Viewer
from opengeodeweb_viewer.vtk_pipeline import BasemapState, ViewerData, VtkPipeline
from tests.basemap_compose_helpers import SHAPE, color_image
from tests.basemap_drape_helpers import basemap_plane, plane_polydata
from tests.mesh.mesh_helpers import SharedObjects

if TYPE_CHECKING:
    from pathlib import Path

GREEN = (0, 255, 0, 255)
BLUE = (0, 0, 255, 255)
RED = (1.0, 0.0, 0.0)
HORIZON_Z = -5.0
# The image covers x and y from -10 to 30, like the basemap
PIXELS_PER_UNIT = 4
# A point of each relief, both over the horizon
ON_LEFT, ON_RIGHT, ON_DETAIL = (2.0, 5.0), (15.0, 5.0), (7.0, 5.0)


def rectangle(x_min: float, x_max: float, z: float) -> vtkPolyData:
    return plane_polydata((x_min, 0, z), (x_max, 0, z), (x_min, 10, z), resolution=4)


def uv_rectangle(x_min: float, x_max: float) -> vtkPolyData:
    """A flat map inside the left relief."""
    flat_map = plane_polydata((x_min, 1, 0), (x_max, 1, 0), (x_min, 9, 0))
    # The plane source gives texture coordinates from 0 to 1
    flat_map.GetPointData().GetTCoords().SetName("basemap_uv")
    return flat_map


def turned_map(start: float, end: float) -> vtkPolyData:
    """A square map from start to end along axes turned around the middle of the left edge of
    the right relief."""
    along, across = np.array([0.96, 0.28, 0.0]), np.array([-0.28, 0.96, 0.0])

    def corner(x: float, y: float) -> tuple[float, float, float]:
        x, y, z = (np.array([10.0, 5.0, 0.0]) + x * along + y * across).tolist()
        return x, y, z

    flat_map = plane_polydata(
        corner(start, start), corner(end, start), corner(start, end), resolution=4
    )
    flat_map.GetPointData().GetTCoords().SetName("basemap_uv")
    return flat_map


def write_data(path: Path, data: vtkPolyData | vtkMultiBlockDataSet) -> VtkPipeline:
    composite = isinstance(data, vtkMultiBlockDataSet)
    writer = vtkXMLMultiBlockDataWriter() if composite else vtkXMLPolyDataWriter()
    writer.SetFileName(str(path))
    writer.SetInputData(data)
    writer.Write()
    reader = vtkXMLMultiBlockDataReader() if composite else vtkXMLPolyDataReader()
    reader.SetFileName(str(path))
    reader.Update()
    return VtkPipeline(reader)


def surfaces_model(surfaces: list[vtkPolyData]) -> vtkMultiBlockDataSet:
    """A model of these surfaces: their flat indices are 2, 3, ..."""
    collection = vtkMultiBlockDataSet()
    for index, surface in enumerate(surfaces):
        collection.SetBlock(index, surface)
    model = vtkMultiBlockDataSet()
    model.SetBlock(0, collection)
    model.GetMetaData(0).Set(vtkCompositeDataSet.NAME(), "surfaces")
    return model


def set_map(  # noqa: PLR0913 one keyword per state of the map
    view: VtkModelView,
    data_id: str,
    color: tuple[int, int, int, int],
    drape_ids: list[str],
    *,
    opacity: float = 1.0,
    crop: bool = False,
    detail_of: str | None = None,
) -> None:
    pipeline = view.get_vtk_pipeline(data_id)
    basemap = BasemapState(
        maps=[("map", ["source"])],
        images={"source": color_image(color)},
        layers={"map": MapState(crop=crop, map="map", opacity=opacity, visible=True)},
        detail_of=detail_of,
        drape_ids=drape_ids,
    )
    compose(basemap, SHAPE)
    pipeline.basemap = basemap
    output = pipeline.reader.GetOutputAsDataSet()
    output.GetPointData().SetTCoords(output.GetPointData().GetArray("basemap_uv"))
    view.refresh_filters(pipeline)
    view.mark_basemaps_dirty()


def add_viewer(view: VtkModelView, viewer_id: str) -> Viewer:
    """A viewer of every data of the view, seen from above."""
    viewer = Viewer.create(viewer_id, vtkWebApplication().GetObjectIdMap())
    view.get_viewers()[viewer_id] = viewer
    viewer.widget.EnabledOff()
    viewer.renderer.SetBackground(0.0, 0.0, 0.0)
    viewer.render_window.SetSize(40 * PIXELS_PER_UNIT, 40 * PIXELS_PER_UNIT)
    for data_id in view.get_data_base():
        view.add_object(viewer, data_id)
        viewer.objects[data_id].actor.GetProperty().LightingOff()
    viewer.objects["horizon"].actor.GetProperty().SetColor(*RED)
    camera = viewer.renderer.GetActiveCamera()
    camera.ParallelProjectionOn()
    camera.SetFocalPoint(10, 10, 0)
    camera.SetPosition(10, 10, 100)
    camera.SetViewUp(0, 1, 0)
    camera.SetParallelScale(20)
    return viewer


def relief_view(
    folder: Path,
    data: dict[str, vtkPolyData | vtkMultiBlockDataSet] | None = None,
    basemap: vtkPolyData | None = None,
) -> tuple[VtkModelView, Viewer]:
    """Two reliefs, "left" and "right", over a red "horizon", under a green "basemap"."""
    view = VtkModelView()
    view.coreServer = SharedObjects()
    view.get_viewer_data = Mock(  # type: ignore[method-assign]
        return_value=ViewerData("", "", viewer_object_type="mesh", viewer_elements_type="polygons")
    )
    reliefs = data or {"left": rectangle(0, 10, 0), "right": rectangle(10, 20, 3)}
    every_data = {
        **reliefs,
        "horizon": rectangle(0, 20, HORIZON_Z),
        "basemap": basemap or basemap_plane(),
    }
    for data_id, output in every_data.items():
        pipeline = write_data(folder / data_id, output)
        view.register_object(data_id, pipeline)
        view.setup_pipeline(pipeline, data_id)
    set_map(view, "basemap", GREEN, [*reliefs, "horizon"])
    return view, add_viewer(view, "viewer_1")


def set_block_opacity(view: VtkModelView, data_id: str, opacity: float) -> None:
    """Color the first surface of a model in blue, with an opacity."""
    view.apply_color(
        Color(
            block_ids=[2],
            color_mode=ColorMode.CONSTANT,
            id=data_id,
            viewer_id="viewer_1",
            color=ColorRGBA(red=0, green=0, blue=255, alpha=opacity),
        )
    )


def add_detail(
    view: VtkModelView,
    folder: Path,
    detail: vtkPolyData | None = None,
    data_id: str = "detail",
) -> None:
    """A blue detail of the basemap, by default on the right part of the left relief."""
    pipeline = write_data(folder / data_id, detail or uv_rectangle(5, 9))
    view.register_object(data_id, pipeline)
    view.setup_pipeline(pipeline, data_id)
    set_map(view, data_id, BLUE, [], detail_of="basemap")
    for viewer in view.get_viewers().values():
        view.add_object(viewer, data_id)


def add_basemap(
    view: VtkModelView,
    folder: Path,
    data_id: str,
    drape_ids: list[str],
    color: tuple[int, int, int, int] = GREEN,
) -> None:
    """Another basemap over the same data, as when the front builds one again: the former one is
    removed later."""
    pipeline = write_data(folder / data_id, basemap_plane())
    view.register_object(data_id, pipeline)
    view.setup_pipeline(pipeline, data_id)
    set_map(view, data_id, color, drape_ids)
    for viewer in view.get_viewers().values():
        view.add_object(viewer, data_id)


def transparent_view(folder: Path, opacity: float, *, model: bool) -> tuple[VtkModelView, Viewer]:
    """A blue relief, a mesh or a surface of a model, over the horizon and under the basemap."""
    relief = rectangle(0, 20, 0)
    view, viewer = relief_view(folder, {"left": surfaces_model([relief]) if model else relief})
    set_relief_opacity(view, opacity, model=model)
    return view, viewer


def set_relief_opacity(view: VtkModelView, opacity: float, *, model: bool) -> None:
    if model:
        set_block_opacity(view, "left", opacity)
    else:
        view.set_color("viewer_1", "left", ColorRGBA(red=0, green=0, blue=255, alpha=opacity))


def picked(viewer: Viewer, point: tuple[float, float]) -> list[str]:
    """The data found at a point by the cell picker, then by the prop picker."""
    x, y = ((value + 10) * PIXELS_PER_UNIT for value in point)
    found = []
    for picker in (vtkCellPicker(), vtkPropPicker()):
        picker.Pick(x, y, 0.0, viewer.renderer)
        found += [
            data_id
            for data_id, viewer_object in viewer.objects.items()
            if viewer_object.actor is picker.GetActor()
        ]
    return found


def with_moved_points(surface: vtkPolyData, offset: float) -> vtkPolyData:
    """A surface with a second CRS, "moved", where its points are further east."""
    moved = vtk_to_numpy(surface.GetPoints().GetData()).astype(float)  # type: ignore[no-untyped-call]
    moved[:, 0] += offset
    array = numpy_to_vtk(moved, deep=True)  # type: ignore[no-untyped-call]
    array.SetName("CRS3D_moved")
    surface.GetPointData().AddArray(array)
    return surface


def display_moved(view: VtkModelView, data_id: str) -> None:
    """Call the RPC on the data and the viewers of the view."""
    generic = VtkGenericView(Mock(), Mock(), view)
    generic.coreServer = view.coreServer
    VtkGenericView.display_crs.__wrapped__(  # type: ignore[attr-defined]
        generic, DisplayCRS(crs_name="moved", dimension=3, id=data_id)
    )


def draw(view: VtkModelView, viewer: Viewer) -> np.ndarray:
    """The image of the viewer, its first row at the south edge, after a render."""
    view.refresh_basemaps(viewer)
    viewer.renderer.ResetCameraClippingRange()
    viewer.render_window.Render()
    window_to_image = vtkWindowToImageFilter()
    window_to_image.SetInput(viewer.render_window)
    window_to_image.ReadFrontBufferOff()
    window_to_image.Update()
    image = window_to_image.GetOutput()
    width, height, _ = image.GetDimensions()
    pixels = vtk_to_numpy(image.GetPointData().GetScalars())  # type: ignore[no-untyped-call]
    return cast("np.ndarray", pixels.reshape(height, width, -1)[..., :3].copy())


def color_at(image: np.ndarray, point: tuple[float, float]) -> list[int]:
    x, y = point
    row, column = int((y + 10) * PIXELS_PER_UNIT), int((x + 10) * PIXELS_PER_UNIT)
    return [int(channel) for channel in image[row, column]]


def horizon_share(view: VtkModelView, viewer: Viewer, point: tuple[float, float]) -> float:
    """How much of the color of a pixel comes from the red horizon below: 0 when it is hidden."""
    actor = viewer.objects["horizon"].actor
    actor.GetProperty().SetColor(*RED)
    red = color_at(draw(view, viewer), point)[0]
    actor.GetProperty().SetColor(0.0, 0.0, 0.0)
    black = color_at(draw(view, viewer), point)[0]
    actor.GetProperty().SetColor(*RED)
    return (red - black) / 255
