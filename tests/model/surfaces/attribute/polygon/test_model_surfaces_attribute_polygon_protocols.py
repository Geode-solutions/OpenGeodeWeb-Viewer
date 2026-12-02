# Standard library imports
import os
from pathlib import Path
from typing import TYPE_CHECKING

from vtkmodules.vtkCommonCore import vtkDoubleArray

# Third party imports
from vtkmodules.vtkIOXML import vtkXMLPolyDataReader, vtkXMLPolyDataWriter

from opengeodeweb_viewer.rpc.model.model_protocols import VtkModelView
from opengeodeweb_viewer.rpc.model.surfaces.attribute.polygon import (
    surfaces_attribute_polygon_protocols,
)
from opengeodeweb_viewer.rpc.model.surfaces.model_surfaces_protocols import (
    VtkModelSurfacesView,
)

# Local application imports

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.conftest import ServerMonitor

VtkModelSurfacesAttributePolygonView = (
    surfaces_attribute_polygon_protocols.VtkModelSurfacesAttributePolygonView
)

# Local constants
model_id = "12345678901234567890123456789012"


def add_polygon_attribute_to_cube(model_id: str) -> None:
    data_folder = Path(os.environ["DATA_FOLDER_PATH"]) / model_id
    for path in data_folder.rglob("Surface_*.vtp"):
        filepath = str(path)
        reader = vtkXMLPolyDataReader()
        reader.SetFileName(filepath)
        reader.Update()
        polydata = reader.GetOutput()

        num_cells = polydata.GetNumberOfCells()
        cell_array = vtkDoubleArray()
        cell_array.SetName("triangle_vertices")
        cell_array.SetNumberOfComponents(1)
        for i in range(num_cells):
            cell_array.InsertNextValue(float(i))

        polydata.GetCellData().AddArray(cell_array)

        writer = vtkXMLPolyDataWriter()
        writer.SetFileName(filepath)
        writer.SetInputData(polydata)
        writer.Write()


def register_model_cube_with_polygon_attribute(
    server: ServerMonitor, dataset_factory: Callable[..., str]
) -> None:
    dataset_factory(data_id=model_id, viewable_file="cube.vtm")
    add_polygon_attribute_to_cube(model_id)
    server.create_data_viewer()
    server.call(
        VtkModelView.model_prefix + VtkModelView.model_schemas_dict["register"]["rpc"],
        [{"id": model_id, "name": "cube.vtm"}],
    )
    server.add_to_viewer(model_id)
    assert server.compare_image("model/cube_register.jpeg")


def test_surfaces_polygon_attribute(
    server: ServerMonitor, dataset_factory: Callable[..., str]
) -> None:

    register_model_cube_with_polygon_attribute(server, dataset_factory)

    # Hide all blocks to ensure visibility of surfaces
    server.call(
        VtkModelSurfacesView.model_surfaces_prefix
        + VtkModelSurfacesView.model_surfaces_schemas_dict["visibility"]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "id": model_id,
                "block_ids": list(range(1, 50)),
                "visibility": False,
            }
        ],
    )
    # Show only surfaces
    server.call(
        VtkModelSurfacesView.model_surfaces_prefix
        + VtkModelSurfacesView.model_surfaces_schemas_dict["visibility"]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "id": model_id,
                "block_ids": list(range(36, 47)),
                "visibility": True,
            }
        ],
    )

    server.call(
        VtkModelSurfacesAttributePolygonView.model_surfaces_attribute_polygon_prefix
        + VtkModelSurfacesAttributePolygonView.model_surfaces_attribute_polygon_schemas_dict[
            "attribute"
        ]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "id": model_id,
                "block_ids": list(range(36, 47)),
                "name": "triangle_vertices",
                "item": 0,
                "points": [
                    0.0,
                    0.0,
                    0.0,
                    0.0,
                    1.0,
                    1.0,
                    1.0,
                    1.0,
                ],
                "minimum": 0.0,
                "maximum": 1.0,
                "no_data_color": {"red": 128, "green": 128, "blue": 128, "alpha": 1.0},
            }
        ],
    )
    assert server.compare_image("model/surfaces/attribute.jpeg")


def test_surfaces_polygon_color_map(
    server: ServerMonitor, dataset_factory: Callable[..., str]
) -> None:

    register_model_cube_with_polygon_attribute(server, dataset_factory)

    # Hide all blocks to ensure visibility of surfaces
    server.call(
        VtkModelSurfacesView.model_surfaces_prefix
        + VtkModelSurfacesView.model_surfaces_schemas_dict["visibility"]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "id": model_id,
                "block_ids": list(range(1, 50)),
                "visibility": False,
            }
        ],
    )
    # Show only surfaces
    server.call(
        VtkModelSurfacesView.model_surfaces_prefix
        + VtkModelSurfacesView.model_surfaces_schemas_dict["visibility"]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "id": model_id,
                "block_ids": list(range(36, 47)),
                "visibility": True,
            }
        ],
    )

    # Set active polygon attribute, item, color map & range
    server.call(
        VtkModelSurfacesAttributePolygonView.model_surfaces_attribute_polygon_prefix
        + VtkModelSurfacesAttributePolygonView.model_surfaces_attribute_polygon_schemas_dict[
            "attribute"
        ]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "id": model_id,
                "block_ids": list(range(36, 47)),
                "name": "triangle_vertices",
                "item": 0,
                "points": [
                    0.0,
                    0.0,
                    0.0,
                    1.0,
                    1.0,
                    1.0,
                    0.0,
                    0.0,
                ],
                "minimum": 0.0,
                "maximum": 1.0,
                "no_data_color": {"red": 128, "green": 128, "blue": 128, "alpha": 1.0},
            }
        ],
    )

    assert server.compare_image("model/surfaces/color_map.jpeg")


def test_surfaces_polygon_color_map_range_update(
    server: ServerMonitor, dataset_factory: Callable[..., str]
) -> None:

    register_model_cube_with_polygon_attribute(server, dataset_factory)

    # Hide all blocks to ensure visibility of surfaces
    server.call(
        VtkModelSurfacesView.model_surfaces_prefix
        + VtkModelSurfacesView.model_surfaces_schemas_dict["visibility"]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "id": model_id,
                "block_ids": list(range(1, 50)),
                "visibility": False,
            }
        ],
    )
    # Show only surfaces
    server.call(
        VtkModelSurfacesView.model_surfaces_prefix
        + VtkModelSurfacesView.model_surfaces_schemas_dict["visibility"]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "id": model_id,
                "block_ids": list(range(36, 47)),
                "visibility": True,
            }
        ],
    )

    # Set active polygon attribute
    server.call(
        VtkModelSurfacesAttributePolygonView.model_surfaces_attribute_polygon_prefix
        + VtkModelSurfacesAttributePolygonView.model_surfaces_attribute_polygon_schemas_dict[
            "attribute"
        ]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "id": model_id,
                "block_ids": list(range(36, 47)),
                "name": "triangle_vertices",
                "item": 0,
                "points": [
                    0.0,
                    0.0,
                    0.0,
                    1.0,
                    1.0,
                    1.0,
                    0.0,
                    0.0,
                ],
                "minimum": 0.0,
                "maximum": 1.0,
                "no_data_color": {"red": 128, "green": 128, "blue": 128, "alpha": 1.0},
            }
        ],
    )

    assert server.compare_image("model/surfaces/color_map.jpeg")

    # Update range via attribute
    server.call(
        VtkModelSurfacesAttributePolygonView.model_surfaces_attribute_polygon_prefix
        + VtkModelSurfacesAttributePolygonView.model_surfaces_attribute_polygon_schemas_dict[
            "attribute"
        ]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "id": model_id,
                "block_ids": list(range(36, 47)),
                "name": "triangle_vertices",
                "item": 0,
                "points": [
                    40.0,
                    0.0,
                    0.0,
                    1.0,
                    45.0,
                    1.0,
                    0.0,
                    0.0,
                ],
                "minimum": 40.0,
                "maximum": 45.0,
                "no_data_color": {"red": 128, "green": 128, "blue": 128, "alpha": 1.0},
            }
        ],
    )

    assert server.compare_image("model/surfaces/updated_color_map.jpeg")


def test_surfaces_polygon_color_map_red_shift(
    server: ServerMonitor, dataset_factory: Callable[..., str]
) -> None:

    register_model_cube_with_polygon_attribute(server, dataset_factory)

    # Hide all blocks to ensure visibility of surfaces
    server.call(
        VtkModelSurfacesView.model_surfaces_prefix
        + VtkModelSurfacesView.model_surfaces_schemas_dict["visibility"]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "id": model_id,
                "block_ids": list(range(1, 50)),
                "visibility": False,
            }
        ],
    )
    # Show only surfaces
    server.call(
        VtkModelSurfacesView.model_surfaces_prefix
        + VtkModelSurfacesView.model_surfaces_schemas_dict["visibility"]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "id": model_id,
                "block_ids": list(range(36, 47)),
                "visibility": True,
            }
        ],
    )

    # Set active polygon attribute
    server.call(
        VtkModelSurfacesAttributePolygonView.model_surfaces_attribute_polygon_prefix
        + VtkModelSurfacesAttributePolygonView.model_surfaces_attribute_polygon_schemas_dict[
            "attribute"
        ]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "id": model_id,
                "block_ids": list(range(36, 47)),
                "name": "triangle_vertices",
                "item": 0,
                "points": [
                    0.0,
                    0.0,
                    0.0,
                    1.0,
                    1.0,
                    1.0,
                    0.0,
                    0.0,
                ],
                "minimum": 0.0,
                "maximum": 1.0,
                "no_data_color": {"red": 128, "green": 128, "blue": 128, "alpha": 1.0},
            }
        ],
    )

    assert server.compare_image("model/surfaces/color_map.jpeg")

    # Update range via attribute
    server.call(
        VtkModelSurfacesAttributePolygonView.model_surfaces_attribute_polygon_prefix
        + VtkModelSurfacesAttributePolygonView.model_surfaces_attribute_polygon_schemas_dict[
            "attribute"
        ]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "id": model_id,
                "block_ids": list(range(36, 47)),
                "name": "triangle_vertices",
                "item": 0,
                "points": [
                    3.0,
                    0.0,
                    0.0,
                    1.0,
                    4.0,
                    1.0,
                    0.0,
                    0.0,
                ],
                "minimum": 3.0,
                "maximum": 4.0,
                "no_data_color": {"red": 128, "green": 128, "blue": 128, "alpha": 1.0},
            }
        ],
    )

    assert server.compare_image("model/surfaces/color_map_red_shift.jpeg")


def test_surfaces_polygon_color_map_rainbow(
    server: ServerMonitor, dataset_factory: Callable[..., str]
) -> None:

    register_model_cube_with_polygon_attribute(server, dataset_factory)

    # Hide all blocks to ensure visibility of surfaces
    server.call(
        VtkModelSurfacesView.model_surfaces_prefix
        + VtkModelSurfacesView.model_surfaces_schemas_dict["visibility"]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "id": model_id,
                "block_ids": list(range(1, 50)),
                "visibility": False,
            }
        ],
    )
    # Show only surfaces
    server.call(
        VtkModelSurfacesView.model_surfaces_prefix
        + VtkModelSurfacesView.model_surfaces_schemas_dict["visibility"]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "id": model_id,
                "block_ids": list(range(36, 47)),
                "visibility": True,
            }
        ],
    )

    # Rainbow Desaturated Map
    server.call(
        VtkModelSurfacesAttributePolygonView.model_surfaces_attribute_polygon_prefix
        + VtkModelSurfacesAttributePolygonView.model_surfaces_attribute_polygon_schemas_dict[
            "attribute"
        ]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "id": model_id,
                "block_ids": list(range(36, 47)),
                "name": "triangle_vertices",
                "item": 0,
                "points": [
                    0.0,
                    71 / 255,
                    71 / 255,
                    219 / 255,
                    0.143 * 50,
                    0,
                    0,
                    92 / 255,
                    0.285 * 50,
                    0,
                    255 / 255,
                    255 / 255,
                    0.429 * 50,
                    0,
                    128 / 255,
                    0,
                    0.571 * 50,
                    255 / 255,
                    255 / 255,
                    0,
                    0.714 * 50,
                    255 / 255,
                    97 / 255,
                    0,
                    0.857 * 50,
                    107 / 255,
                    0,
                    0,
                    50.0,
                    224 / 255,
                    77 / 255,
                    77 / 255,
                ],
                "minimum": 0.0,
                "maximum": 50.0,
                "no_data_color": {"red": 128, "green": 128, "blue": 128, "alpha": 1.0},
            }
        ],
    )

    assert server.compare_image("model/surfaces/color_map_rainbow_initial.jpeg")

    # Update rainbow range via attribute
    server.call(
        VtkModelSurfacesAttributePolygonView.model_surfaces_attribute_polygon_prefix
        + VtkModelSurfacesAttributePolygonView.model_surfaces_attribute_polygon_schemas_dict[
            "attribute"
        ]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "id": model_id,
                "block_ids": list(range(36, 47)),
                "name": "triangle_vertices",
                "item": 0,
                "points": [
                    5.0,
                    71 / 255,
                    71 / 255,
                    219 / 255,
                    5.0 + 0.143 * 10,
                    0,
                    0,
                    92 / 255,
                    5.0 + 0.285 * 10,
                    0,
                    255 / 255,
                    255 / 255,
                    5.0 + 0.429 * 10,
                    0,
                    128 / 255,
                    0,
                    5.0 + 0.571 * 10,
                    255 / 255,
                    255 / 255,
                    0,
                    5.0 + 0.714 * 10,
                    255 / 255,
                    97 / 255,
                    0,
                    5.0 + 0.857 * 10,
                    107 / 255,
                    0,
                    0,
                    15.0,
                    224 / 255,
                    77 / 255,
                    77 / 255,
                ],
                "minimum": 5.0,
                "maximum": 15.0,
                "no_data_color": {"red": 128, "green": 128, "blue": 128, "alpha": 1.0},
            }
        ],
    )

    assert server.compare_image("model/surfaces/color_map_rainbow.jpeg")
