# Standard library imports
from typing import TYPE_CHECKING

# Third party imports
import numpy as np
from vtkmodules.util.numpy_support import vtk_to_numpy
from vtkmodules.vtkIOImage import vtkJPEGReader

# Local application imports
from opengeodeweb_viewer.rpc.mesh.mesh_protocols import VtkMeshView
from opengeodeweb_viewer.rpc.mesh.polygons.polygons_protocols import VtkMeshPolygonsView
from opengeodeweb_viewer.rpc.viewer.viewer_protocols import VtkViewerView

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.conftest import ServerMonitor

# Local constants
mesh_id = "folded0surface0000000000000000ab"
POLYGON_COLOR = 200
# Rows and columns of each part of the surface in the render, counted from its top left corner
FRONT_SHEET = (slice(125, 166), slice(82, 101))
BACK_SHEET = (slice(125, 166), slice(140, 201))
GRAZING_FLAP = (slice(183, 193), slice(80, 221))
# A single headlight left the flap, 10 degrees off edge-on, at 35 of 200 (issue #216)
MIN_GRAZING_BRIGHTNESS = POLYGON_COLOR / 2
# The back sheet is only 8 degrees off the front one: it must be lit like it
MAX_BACK_FRONT_GAP = 5


def render_brightness(server: ServerMonitor, region: tuple[slice, slice]) -> float:
    """Mean brightness of a region of the render the last compare_image call saved."""
    reader = vtkJPEGReader()
    reader.SetFileName(str(server.test_output_dir / "test.jpeg"))
    reader.Update()
    image = reader.GetOutput()
    width, height, _ = image.GetDimensions()
    scalars = vtk_to_numpy(image.GetPointData().GetScalars())  # type: ignore[no-untyped-call]
    pixels = scalars.reshape(height, width, -1)
    # VTK images start at the bottom row
    return float(np.mean(pixels[::-1][region]))


def test_polygons_lighting_folded_surface(
    server: ServerMonitor, dataset_factory: Callable[..., str]
) -> None:
    """A surface folded onto itself: a lower sheet facing up, an upper sheet folded back 8 degrees
    over it, facing down, and a flap rising towards the camera, seen 10 degrees off edge-on.
    The camera sees the lower sheet's front, the upper sheet's back and the flap's front."""
    dataset_factory(
        data_id=mesh_id, viewable_file="folded_surface.vtp", viewer_elements_type="polygons"
    )
    server.create_data_viewer()
    server.call(
        VtkMeshView.mesh_prefix + VtkMeshView.mesh_schemas_dict["register"]["rpc"],
        [{"id": mesh_id, "name": "folded_surface.vtp"}],
    )
    server.add_to_viewer(mesh_id)

    server.call(
        VtkMeshPolygonsView.mesh_polygons_prefix
        + VtkMeshPolygonsView.mesh_polygons_schemas_dict["color"]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "id": mesh_id,
                "color": {
                    "red": POLYGON_COLOR,
                    "green": POLYGON_COLOR,
                    "blue": POLYGON_COLOR,
                    "alpha": 1.0,
                },
            }
        ],
    )
    # Looks along +y, 40 degrees above the sheets
    camera_options = {
        "focal_point": [2.0, 0.85, 0.2],
        "view_up": [0.0, 0.64279, 0.76604],
        "position": [2.0, -9.8746, 9.199],
        "view_angle": 30.0,
        "clipping_range": [5.0, 25.0],
    }
    server.call(
        VtkViewerView.viewer_prefix + VtkViewerView.viewer_schemas_dict["update_camera"]["rpc"],
        [{"viewer_id": "viewer_1", "camera_options": camera_options}],
    )
    assert server.compare_image("mesh/polygons/lighting_folded_surface.jpeg")
    assert render_brightness(server, GRAZING_FLAP) >= MIN_GRAZING_BRIGHTNESS
    front = render_brightness(server, FRONT_SHEET)
    assert abs(render_brightness(server, BACK_SHEET) - front) <= MAX_BACK_FRONT_GAP
