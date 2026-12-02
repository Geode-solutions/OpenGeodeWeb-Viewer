# Standard library imports

from typing import TYPE_CHECKING

from opengeodeweb_viewer.rpc.mesh.cells.attribute.vertex.cells_attribute_vertex_protocols import (
    VtkMeshCellsAttributeVertexView,
)

# Third party imports
from opengeodeweb_viewer.rpc.mesh.mesh_protocols import VtkMeshView

# Local application imports

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.conftest import ServerMonitor

# Local constants
mesh_id = "12345678901234567890123456789012"


def test_register(server: ServerMonitor, dataset_factory: Callable[..., str]) -> None:

    dataset_factory(
        data_id=mesh_id,
        viewable_file="regular_grid_2d.vti",
        viewer_elements_type="cells",
    )

    server.create_data_viewer()
    server.call(
        VtkMeshView.mesh_prefix + VtkMeshView.mesh_schemas_dict["register"]["rpc"],
        [{"id": mesh_id, "name": "regular_grid_2d.vti"}],
    )
    server.add_to_viewer(mesh_id)


def test_cells_vertex_color_map(server: ServerMonitor, dataset_factory: Callable[..., str]) -> None:

    test_register(server, dataset_factory)

    # Set active attribute, item, range and color map in a single call
    server.call(
        VtkMeshCellsAttributeVertexView.mesh_cells_attribute_vertex_prefix
        + VtkMeshCellsAttributeVertexView.mesh_cells_attribute_vertex_schemas_dict["attribute"][
            "rpc"
        ],
        [
            {
                "viewer_id": "viewer_1",
                "id": mesh_id,
                "name": "points",
                "item": 0,
                "points": [
                    2.0,
                    0,
                    0,
                    1.0,
                    498.0,
                    1.0,
                    0,
                    0,
                ],
                "minimum": 2.0,
                "maximum": 498.0,
                "no_data_color": {"red": 128, "green": 128, "blue": 128, "alpha": 1.0},
            }
        ],
    )

    assert server.compare_image("mesh/cells/vertex_color_map.jpeg")


def test_cells_vertex_color_map_range_update(
    server: ServerMonitor, dataset_factory: Callable[..., str]
) -> None:

    test_register(server, dataset_factory)

    # Set active attribute, item, range and color map
    server.call(
        VtkMeshCellsAttributeVertexView.mesh_cells_attribute_vertex_prefix
        + VtkMeshCellsAttributeVertexView.mesh_cells_attribute_vertex_schemas_dict["attribute"][
            "rpc"
        ],
        [
            {
                "viewer_id": "viewer_1",
                "id": mesh_id,
                "name": "points",
                "item": 0,
                "points": [
                    2.0,
                    0,
                    0,
                    1.0,
                    498.0,
                    1.0,
                    0,
                    0,
                ],
                "minimum": 2.0,
                "maximum": 498.0,
                "no_data_color": {"red": 128, "green": 128, "blue": 128, "alpha": 1.0},
            }
        ],
    )

    assert server.compare_image("mesh/cells/vertex_color_map.jpeg")

    # Update range via color map
    server.call(
        VtkMeshCellsAttributeVertexView.mesh_cells_attribute_vertex_prefix
        + VtkMeshCellsAttributeVertexView.mesh_cells_attribute_vertex_schemas_dict["attribute"][
            "rpc"
        ],
        [
            {
                "viewer_id": "viewer_1",
                "id": mesh_id,
                "name": "points",
                "item": 0,
                "points": [
                    200.0,
                    0,
                    0,
                    1.0,
                    300.0,
                    1.0,
                    0,
                    0,
                ],
                "minimum": 200.0,
                "maximum": 300.0,
                "no_data_color": {"red": 128, "green": 128, "blue": 128, "alpha": 1.0},
            }
        ],
    )

    assert server.compare_image("mesh/cells/vertex_color_map_range_update.jpeg")


def test_cells_vertex_color_map_red_shift(
    server: ServerMonitor, dataset_factory: Callable[..., str]
) -> None:

    test_register(server, dataset_factory)

    # Set active attribute, item, range and color map
    server.call(
        VtkMeshCellsAttributeVertexView.mesh_cells_attribute_vertex_prefix
        + VtkMeshCellsAttributeVertexView.mesh_cells_attribute_vertex_schemas_dict["attribute"][
            "rpc"
        ],
        [
            {
                "viewer_id": "viewer_1",
                "id": mesh_id,
                "name": "points",
                "item": 0,
                "points": [
                    2.0,
                    0,
                    0,
                    1.0,
                    498.0,
                    1.0,
                    0,
                    0,
                ],
                "minimum": 2.0,
                "maximum": 498.0,
                "no_data_color": {"red": 128, "green": 128, "blue": 128, "alpha": 1.0},
            }
        ],
    )

    assert server.compare_image("mesh/cells/vertex_color_map.jpeg")

    # Update range via color map
    server.call(
        VtkMeshCellsAttributeVertexView.mesh_cells_attribute_vertex_prefix
        + VtkMeshCellsAttributeVertexView.mesh_cells_attribute_vertex_schemas_dict["attribute"][
            "rpc"
        ],
        [
            {
                "viewer_id": "viewer_1",
                "id": mesh_id,
                "name": "points",
                "item": 0,
                "points": [
                    0.0,
                    0,
                    0,
                    1.0,
                    50.0,
                    1.0,
                    0,
                    0,
                ],
                "minimum": 0.0,
                "maximum": 50.0,
                "no_data_color": {"red": 128, "green": 128, "blue": 128, "alpha": 1.0},
            }
        ],
    )

    assert server.compare_image("mesh/cells/vertex_color_map_red_shift.jpeg")


def test_cells_vertex_color_map_rainbow(
    server: ServerMonitor, dataset_factory: Callable[..., str]
) -> None:

    test_register(server, dataset_factory)

    # Rainbow Desaturated Map
    server.call(
        VtkMeshCellsAttributeVertexView.mesh_cells_attribute_vertex_prefix
        + VtkMeshCellsAttributeVertexView.mesh_cells_attribute_vertex_schemas_dict["attribute"][
            "rpc"
        ],
        [
            {
                "viewer_id": "viewer_1",
                "id": mesh_id,
                "name": "points",
                "item": 0,
                "points": [
                    2.0,
                    71 / 255,
                    71 / 255,
                    219 / 255,
                    2.0 + 0.143 * 496,
                    0,
                    0,
                    92 / 255,
                    2.0 + 0.285 * 496,
                    0,
                    255 / 255,
                    255 / 255,
                    2.0 + 0.429 * 496,
                    0,
                    128 / 255,
                    0,
                    2.0 + 0.571 * 496,
                    255 / 255,
                    255 / 255,
                    0,
                    2.0 + 0.714 * 496,
                    255 / 255,
                    97 / 255,
                    0,
                    2.0 + 0.857 * 496,
                    107 / 255,
                    0,
                    0,
                    498.0,
                    224 / 255,
                    77 / 255,
                    77 / 255,
                ],
                "minimum": 2.0,
                "maximum": 498.0,
                "no_data_color": {"red": 128, "green": 128, "blue": 128, "alpha": 1.0},
            }
        ],
    )

    assert server.compare_image("mesh/cells/vertex_color_map_rainbow_initial.jpeg")

    # Set scalar range via color map
    server.call(
        VtkMeshCellsAttributeVertexView.mesh_cells_attribute_vertex_prefix
        + VtkMeshCellsAttributeVertexView.mesh_cells_attribute_vertex_schemas_dict["attribute"][
            "rpc"
        ],
        [
            {
                "viewer_id": "viewer_1",
                "id": mesh_id,
                "name": "points",
                "item": 0,
                "points": [
                    50.0,
                    71 / 255,
                    71 / 255,
                    219 / 255,
                    50.0 + 0.143 * 150,
                    0,
                    0,
                    92 / 255,
                    50.0 + 0.285 * 150,
                    0,
                    255 / 255,
                    255 / 255,
                    50.0 + 0.429 * 150,
                    0,
                    128 / 255,
                    0,
                    50.0 + 0.571 * 150,
                    255 / 255,
                    255 / 255,
                    0,
                    50.0 + 0.714 * 150,
                    255 / 255,
                    97 / 255,
                    0,
                    50.0 + 0.857 * 150,
                    107 / 255,
                    0,
                    0,
                    200.0,
                    224 / 255,
                    77 / 255,
                    77 / 255,
                ],
                "minimum": 50.0,
                "maximum": 200.0,
                "no_data_color": {"red": 128, "green": 128, "blue": 128, "alpha": 1.0},
            }
        ],
    )

    assert server.compare_image("mesh/cells/vertex_color_map_rainbow.jpeg")


def test_cells_vertex_attribute_item(
    server: ServerMonitor, dataset_factory: Callable[..., str]
) -> None:
    test_register(server, dataset_factory)

    # Set active attribute with a vector component (points, item 1)
    server.call(
        VtkMeshCellsAttributeVertexView.mesh_cells_attribute_vertex_prefix
        + VtkMeshCellsAttributeVertexView.mesh_cells_attribute_vertex_schemas_dict["attribute"][
            "rpc"
        ],
        [
            {
                "viewer_id": "viewer_1",
                "id": mesh_id,
                "name": "points",
                "item": 1,
                "points": [
                    2.0,
                    0,
                    0,
                    1.0,
                    498.0,
                    1.0,
                    0,
                    0,
                ],
                "minimum": 2.0,
                "maximum": 498.0,
                "no_data_color": {"red": 128, "green": 128, "blue": 128, "alpha": 1.0},
            }
        ],
    )

    assert server.compare_image("mesh/cells/vertex_attribute_item.jpeg")
