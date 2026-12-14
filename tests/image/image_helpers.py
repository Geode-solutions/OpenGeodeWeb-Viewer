import math
from pathlib import Path
from typing import TYPE_CHECKING

from vtkmodules.vtkIOImage import vtkPNGReader
from vtkmodules.vtkIOXML import vtkXMLImageDataReader
from vtkmodules.vtkWebCore import vtkWebApplication

from opengeodeweb_viewer.rpc.image.image_protocols import VtkImageView
from opengeodeweb_viewer.rpc.viewer.viewer_protocols import VtkViewerView
from opengeodeweb_viewer.viewer import Viewer
from opengeodeweb_viewer.vtk_pipeline import ViewerData, VtkPipeline
from tests.mesh.mesh_helpers import SharedObjects

if TYPE_CHECKING:
    from collections.abc import Callable

    import pytest
    from vtkmodules.vtkCommonDataModel import vtkImageData

    from opengeodeweb_viewer.rpc.mesh.mesh_protocols import VtkMeshView
    from opengeodeweb_viewer.viewer import ViewerObject
    from tests.conftest import ServerMonitor


image_id = "123456789012345678901234567image"
DATA_PATH = Path(__file__).parent.parent / "data"

# A rendered pixel lies between the colors of the image points around it
COLOR_TOLERANCE = 3
HAT_SIZE = 512

type Color = tuple[int, int, int]


def image_rpc(name: str) -> str:
    return VtkImageView.image_prefix + VtkImageView.image_schemas_dict[name]["rpc"]


def register_image(
    server: ServerMonitor,
    dataset_factory: Callable[..., str],
    viewable_file: str,
    geode_object_type: str,
) -> None:
    dataset_factory(
        data_id=image_id,
        viewable_file=viewable_file,
        viewer_object_type="image",
        geode_object_type=geode_object_type,
        viewer_elements_type="polygons" if geode_object_type == "RasterImage2D" else "polyhedra",
    )
    server.create_data_viewer()
    server.call(image_rpc("register"), [{"id": image_id, "name": viewable_file}])
    server.add_to_viewer(image_id)


def register_image_2d(server: ServerMonitor, dataset_factory: Callable[..., str]) -> None:
    register_image(server, dataset_factory, "hat_lambert2SG.vti", "RasterImage2D")


def register_image_3d(server: ServerMonitor, dataset_factory: Callable[..., str]) -> None:
    register_image(server, dataset_factory, "raster_image_3d.vti", "RasterImage3D")


def take_screenshot(server: ServerMonitor) -> vtkImageData:
    rpc = VtkViewerView.viewer_prefix + VtkViewerView.viewer_schemas_dict["take_screenshot"]["rpc"]
    server.call(
        rpc,
        [
            {
                "viewer_id": "viewer_1",
                "filename": "image_colors",
                "output_extension": "png",
                "include_background": True,
            }
        ],
    )
    path = server.test_output_dir / "image_colors.png"
    path.write_bytes(server.get_result(rpc)["blob"])
    reader = vtkPNGReader()
    reader.SetFileName(str(path))
    reader.Update()
    screenshot: vtkImageData = reader.GetOutput()
    return screenshot


def screenshot_pixel(screenshot: vtkImageData, x: int, y: int) -> Color:
    width = screenshot.GetDimensions()[0]
    red, green, blue = screenshot.GetPointData().GetScalars().GetTuple(y * width + x)[:3]
    return int(red), int(green), int(blue)


def screenshot_center(screenshot: vtkImageData) -> tuple[int, int]:
    width, height, _ = screenshot.GetDimensions()
    return width // 2, height // 2


def hat_bar_pixel(screenshot: vtkImageData) -> tuple[int, int]:
    """Pixel of the point (60, 256) of the hat image, in the middle of its left bar."""
    # The camera reset fits the bounding sphere of the image in the 30 degrees view angle
    radius = math.hypot(HAT_SIZE - 1, HAT_SIZE - 1) / 2
    pixels_per_point = screenshot.GetDimensions()[1] / 2 * math.cos(math.radians(15)) / radius
    center_x, center_y = screenshot_center(screenshot)
    middle = (HAT_SIZE - 1) / 2
    return round(center_x + (60 - middle) * pixels_per_point), center_y


def image_colors_around(viewable_file: str, i_range: range, j_range: range, k: int) -> list[Color]:
    reader = vtkXMLImageDataReader()
    reader.SetFileName(str(DATA_PATH / viewable_file))
    reader.Update()
    image = reader.GetOutput()
    nx, ny, _ = image.GetDimensions()
    colors = image.GetPointData().GetArray("Color")
    result: list[Color] = []
    for j in j_range:
        for i in i_range:
            red, green, blue = colors.GetTuple3((k * ny + j) * nx + i)
            result.append((int(red), int(green), int(blue)))
    return result


def hat_bar_colors() -> list[Color]:
    # A single color, around the point (60, 256) wider than a rendered pixel
    return image_colors_around("hat_lambert2SG.vti", range(50, 71), range(240, 273), 0)


def assert_between(pixel: Color, colors: list[Color]) -> None:
    for channel in range(3):
        values = [color[channel] for color in colors]
        assert min(values) - COLOR_TOLERANCE <= pixel[channel] <= max(values) + COLOR_TOLERANCE, (
            f"rendered {pixel} is not a color of the image around it: {set(colors)}"
        )


def missing_data(data_id: str) -> None:
    msg = f"Data with id {data_id} not found in database"
    raise LookupError(msg)


def image_viewer(
    view: VtkImageView | VtkMeshView,
    monkeypatch: pytest.MonkeyPatch,
    viewer_object_type: str,
) -> ViewerObject:
    """The image, read as a data of viewer_object_type, shown in a viewer of the view."""
    view.coreServer = SharedObjects()
    monkeypatch.setattr(
        view,
        "get_viewer_data",
        lambda data_id: ViewerData(data_id, "hat_lambert2SG.vti", viewer_object_type, "polygons"),
    )
    reader = vtkXMLImageDataReader()
    reader.SetFileName(str(DATA_PATH / "hat_lambert2SG.vti"))
    reader.Update()
    pipeline = VtkPipeline(reader)
    view.setup_pipeline(pipeline, image_id)
    view.get_data_base()[image_id] = pipeline
    viewer = Viewer.create("viewer_1", vtkWebApplication().GetObjectIdMap())
    view.get_viewers()["viewer_1"] = viewer
    view.add_object(viewer, image_id)
    return viewer.objects[image_id]
