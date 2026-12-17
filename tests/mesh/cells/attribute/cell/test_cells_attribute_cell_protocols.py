# Standard library imports

from typing import TYPE_CHECKING

from opengeodeweb_viewer.rpc.mesh.cells.attribute.cell.cells_attribute_cell_protocols import (
    VtkMeshCellsAttributeCellView,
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


def test_cells_cell_color_map(server: ServerMonitor, dataset_factory: Callable[..., str]) -> None:

    test_register(server, dataset_factory)

    # Set active attribute, item, range and color map
    server.call(
        VtkMeshCellsAttributeCellView.mesh_cells_attribute_cell_prefix
        + VtkMeshCellsAttributeCellView.mesh_cells_attribute_cell_schemas_dict["attribute"]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "id": mesh_id,
                "name": "RGB_data",
                "item": 0,
                "points": [
                    0.0,
                    0,
                    0,
                    1.0,
                    255.0,
                    1.0,
                    0,
                    0,
                ],
                "minimum": 0.0,
                "maximum": 255.0,
                "no_data_color": {"red": 128, "green": 128, "blue": 128, "alpha": 1.0},
            }
        ],
    )

    assert server.compare_image("mesh/cells/cell_color_map.jpeg")


def test_cells_cell_color_map_range_update(
    server: ServerMonitor, dataset_factory: Callable[..., str]
) -> None:

    test_register(server, dataset_factory)

    # Set active attribute, item, range and color map
    server.call(
        VtkMeshCellsAttributeCellView.mesh_cells_attribute_cell_prefix
        + VtkMeshCellsAttributeCellView.mesh_cells_attribute_cell_schemas_dict["attribute"]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "id": mesh_id,
                "name": "RGB_data",
                "item": 0,
                "points": [
                    0.0,
                    0,
                    0,
                    1.0,
                    255.0,
                    1.0,
                    0,
                    0,
                ],
                "minimum": 0.0,
                "maximum": 255.0,
                "no_data_color": {"red": 128, "green": 128, "blue": 128, "alpha": 1.0},
            }
        ],
    )

    assert server.compare_image("mesh/cells/cell_color_map.jpeg")

    # Update range via attribute
    server.call(
        VtkMeshCellsAttributeCellView.mesh_cells_attribute_cell_prefix
        + VtkMeshCellsAttributeCellView.mesh_cells_attribute_cell_schemas_dict["attribute"]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "id": mesh_id,
                "name": "RGB_data",
                "item": 0,
                "points": [
                    100.0,
                    0,
                    0,
                    1.0,
                    150.0,
                    1.0,
                    0,
                    0,
                ],
                "minimum": 100.0,
                "maximum": 150.0,
                "no_data_color": {"red": 128, "green": 128, "blue": 128, "alpha": 1.0},
            }
        ],
    )

    assert server.compare_image("mesh/cells/cell_color_map_range_update.jpeg")


def test_cells_cell_color_map_red_shift(
    server: ServerMonitor, dataset_factory: Callable[..., str]
) -> None:

    test_register(server, dataset_factory)

    # Set active attribute, item, range and color map
    server.call(
        VtkMeshCellsAttributeCellView.mesh_cells_attribute_cell_prefix
        + VtkMeshCellsAttributeCellView.mesh_cells_attribute_cell_schemas_dict["attribute"]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "id": mesh_id,
                "name": "RGB_data",
                "item": 0,
                "points": [
                    0.0,
                    0,
                    0,
                    1.0,
                    255.0,
                    1.0,
                    0,
                    0,
                ],
                "minimum": 0.0,
                "maximum": 255.0,
                "no_data_color": {"red": 128, "green": 128, "blue": 128, "alpha": 1.0},
            }
        ],
    )

    assert server.compare_image("mesh/cells/cell_color_map.jpeg")

    # Update range via attribute
    server.call(
        VtkMeshCellsAttributeCellView.mesh_cells_attribute_cell_prefix
        + VtkMeshCellsAttributeCellView.mesh_cells_attribute_cell_schemas_dict["attribute"]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "id": mesh_id,
                "name": "RGB_data",
                "item": 0,
                "points": [
                    0.0,
                    0,
                    0,
                    1.0,
                    20.0,
                    1.0,
                    0,
                    0,
                ],
                "minimum": 0.0,
                "maximum": 20.0,
                "no_data_color": {"red": 128, "green": 128, "blue": 128, "alpha": 1.0},
            }
        ],
    )

    assert server.compare_image("mesh/cells/cell_color_map_red_shift.jpeg")


def test_cells_cell_color_map_rainbow(
    server: ServerMonitor, dataset_factory: Callable[..., str]
) -> None:

    test_register(server, dataset_factory)

    # Rainbow Desaturated Map
    server.call(
        VtkMeshCellsAttributeCellView.mesh_cells_attribute_cell_prefix
        + VtkMeshCellsAttributeCellView.mesh_cells_attribute_cell_schemas_dict["attribute"]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "id": mesh_id,
                "name": "RGB_data",
                "item": 0,
                "points": [
                    0.0,
                    71 / 255,
                    71 / 255,
                    219 / 255,
                    0.143 * 255,
                    0,
                    0,
                    92 / 255,
                    0.285 * 255,
                    0,
                    255 / 255,
                    255 / 255,
                    0.429 * 255,
                    0,
                    128 / 255,
                    0,
                    0.571 * 255,
                    255 / 255,
                    255 / 255,
                    0,
                    0.714 * 255,
                    255 / 255,
                    97 / 255,
                    0,
                    0.857 * 255,
                    107 / 255,
                    0,
                    0,
                    255.0,
                    224 / 255,
                    77 / 255,
                    77 / 255,
                ],
                "minimum": 0.0,
                "maximum": 255.0,
                "no_data_color": {"red": 128, "green": 128, "blue": 128, "alpha": 1.0},
            }
        ],
    )

    assert server.compare_image("mesh/cells/cell_color_map_rainbow_initial.jpeg")

    # Update range via attribute
    server.call(
        VtkMeshCellsAttributeCellView.mesh_cells_attribute_cell_prefix
        + VtkMeshCellsAttributeCellView.mesh_cells_attribute_cell_schemas_dict["attribute"]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "id": mesh_id,
                "name": "RGB_data",
                "item": 0,
                "points": [
                    50.0,
                    71 / 255,
                    71 / 255,
                    219 / 255,
                    50.0 + 0.143 * 50,
                    0,
                    0,
                    92 / 255,
                    50.0 + 0.285 * 50,
                    0,
                    255 / 255,
                    255 / 255,
                    50.0 + 0.429 * 50,
                    0,
                    128 / 255,
                    0,
                    50.0 + 0.571 * 50,
                    255 / 255,
                    255 / 255,
                    0,
                    50.0 + 0.714 * 50,
                    255 / 255,
                    97 / 255,
                    0,
                    50.0 + 0.857 * 50,
                    107 / 255,
                    0,
                    0,
                    100.0,
                    224 / 255,
                    77 / 255,
                    77 / 255,
                ],
                "minimum": 50.0,
                "maximum": 100.0,
                "no_data_color": {"red": 128, "green": 128, "blue": 128, "alpha": 1.0},
            }
        ],
    )

    assert server.compare_image("mesh/cells/cell_color_map_rainbow.jpeg")


def test_cells_cell_attribute_item(
    server: ServerMonitor, dataset_factory: Callable[..., str]
) -> None:

    test_register(server, dataset_factory)

    server.call(
        VtkMeshCellsAttributeCellView.mesh_cells_attribute_cell_prefix
        + VtkMeshCellsAttributeCellView.mesh_cells_attribute_cell_schemas_dict["attribute"]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "id": mesh_id,
                "name": "RGB_data",
                "item": 1,
                "points": [
                    0.0,
                    0,
                    0,
                    1.0,
                    255.0,
                    1.0,
                    0,
                    0,
                ],
                "minimum": 0.0,
                "maximum": 255.0,
                "no_data_color": {"red": 128, "green": 128, "blue": 128, "alpha": 1.0},
            }
        ],
    )

    assert server.compare_image("mesh/cells/cell_color_map_item.jpeg")
