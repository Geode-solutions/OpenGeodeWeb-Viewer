# Standard library imports

from typing import TYPE_CHECKING

from opengeodeweb_viewer.rpc.model.corners.attribute.vertex import (
    corners_attribute_vertex_protocols,
)

# Third party imports
from opengeodeweb_viewer.rpc.model.corners.model_corners_protocols import (
    VtkModelCornersView,
)

# Local application imports
from tests.model.test_model_protocols import test_register_model_cube

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.conftest import ServerMonitor

VtkModelCornersAttributeVertexView = (
    corners_attribute_vertex_protocols.VtkModelCornersAttributeVertexView
)

# Local constants
model_id = "12345678901234567890123456789012"


def test_corners_vertex_attribute(
    server: ServerMonitor, dataset_factory: Callable[..., str]
) -> None:

    test_register_model_cube(server, dataset_factory)

    # Hide all blocks to ensure visibility of corners
    server.call(
        VtkModelCornersView.model_corners_prefix
        + VtkModelCornersView.model_corners_schemas_dict["visibility"]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "id": model_id,
                "block_ids": list(range(1, 50)),
                "visibility": False,
            }
        ],
    )
    # Show only corners
    server.call(
        VtkModelCornersView.model_corners_prefix
        + VtkModelCornersView.model_corners_schemas_dict["visibility"]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "id": model_id,
                "block_ids": list(range(1, 13)),
                "visibility": True,
            }
        ],
    )

    server.call(
        VtkModelCornersAttributeVertexView.model_corners_attribute_vertex_prefix
        + VtkModelCornersAttributeVertexView.model_corners_attribute_vertex_schemas_dict[
            "attribute"
        ]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "id": model_id,
                "block_ids": list(range(1, 13)),
                "name": "unique vertices",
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
    assert server.compare_image("model/corners/vertex_attribute.jpeg")


def test_corners_vertex_color_map(
    server: ServerMonitor, dataset_factory: Callable[..., str]
) -> None:

    test_register_model_cube(server, dataset_factory)

    # Hide all blocks to ensure visibility of corners
    server.call(
        VtkModelCornersView.model_corners_prefix
        + VtkModelCornersView.model_corners_schemas_dict["visibility"]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "id": model_id,
                "block_ids": list(range(1, 50)),
                "visibility": False,
            }
        ],
    )
    # Show only corners
    server.call(
        VtkModelCornersView.model_corners_prefix
        + VtkModelCornersView.model_corners_schemas_dict["visibility"]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "id": model_id,
                "block_ids": list(range(1, 13)),
                "visibility": True,
            }
        ],
    )

    # Set active vertex attribute, item, color map & range
    server.call(
        VtkModelCornersAttributeVertexView.model_corners_attribute_vertex_prefix
        + VtkModelCornersAttributeVertexView.model_corners_attribute_vertex_schemas_dict[
            "attribute"
        ]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "id": model_id,
                "block_ids": list(range(1, 13)),
                "name": "unique vertices",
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

    assert server.compare_image("model/corners/vertex_color_map.jpeg")


def test_corners_vertex_color_map_range_update(
    server: ServerMonitor, dataset_factory: Callable[..., str]
) -> None:

    test_register_model_cube(server, dataset_factory)

    # Hide all blocks to ensure visibility of corners
    server.call(
        VtkModelCornersView.model_corners_prefix
        + VtkModelCornersView.model_corners_schemas_dict["visibility"]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "id": model_id,
                "block_ids": list(range(1, 50)),
                "visibility": False,
            }
        ],
    )
    # Show only corners
    server.call(
        VtkModelCornersView.model_corners_prefix
        + VtkModelCornersView.model_corners_schemas_dict["visibility"]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "id": model_id,
                "block_ids": list(range(1, 13)),
                "visibility": True,
            }
        ],
    )

    # Set active vertex attribute
    server.call(
        VtkModelCornersAttributeVertexView.model_corners_attribute_vertex_prefix
        + VtkModelCornersAttributeVertexView.model_corners_attribute_vertex_schemas_dict[
            "attribute"
        ]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "id": model_id,
                "block_ids": list(range(1, 13)),
                "name": "unique vertices",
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

    assert server.compare_image("model/corners/vertex_color_map.jpeg")

    # Update range via attribute
    server.call(
        VtkModelCornersAttributeVertexView.model_corners_attribute_vertex_prefix
        + VtkModelCornersAttributeVertexView.model_corners_attribute_vertex_schemas_dict[
            "attribute"
        ]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "id": model_id,
                "block_ids": list(range(1, 13)),
                "name": "unique vertices",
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

    assert server.compare_image("model/corners/updated_vertex_color_map.jpeg")


def test_corners_vertex_color_map_red_shift(
    server: ServerMonitor, dataset_factory: Callable[..., str]
) -> None:

    test_register_model_cube(server, dataset_factory)

    # Hide all blocks to ensure visibility of corners
    server.call(
        VtkModelCornersView.model_corners_prefix
        + VtkModelCornersView.model_corners_schemas_dict["visibility"]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "id": model_id,
                "block_ids": list(range(1, 50)),
                "visibility": False,
            }
        ],
    )
    # Show only corners
    server.call(
        VtkModelCornersView.model_corners_prefix
        + VtkModelCornersView.model_corners_schemas_dict["visibility"]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "id": model_id,
                "block_ids": list(range(1, 13)),
                "visibility": True,
            }
        ],
    )

    # Set active vertex attribute
    server.call(
        VtkModelCornersAttributeVertexView.model_corners_attribute_vertex_prefix
        + VtkModelCornersAttributeVertexView.model_corners_attribute_vertex_schemas_dict[
            "attribute"
        ]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "id": model_id,
                "block_ids": list(range(1, 13)),
                "name": "unique vertices",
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

    assert server.compare_image("model/corners/vertex_color_map.jpeg")

    # Update range via attribute
    server.call(
        VtkModelCornersAttributeVertexView.model_corners_attribute_vertex_prefix
        + VtkModelCornersAttributeVertexView.model_corners_attribute_vertex_schemas_dict[
            "attribute"
        ]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "id": model_id,
                "block_ids": list(range(1, 13)),
                "name": "unique vertices",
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

    assert server.compare_image("model/corners/vertex_color_map.jpeg")


def test_corners_vertex_color_map_rainbow(
    server: ServerMonitor, dataset_factory: Callable[..., str]
) -> None:

    test_register_model_cube(server, dataset_factory)

    # Hide all blocks to ensure visibility of corners
    server.call(
        VtkModelCornersView.model_corners_prefix
        + VtkModelCornersView.model_corners_schemas_dict["visibility"]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "id": model_id,
                "block_ids": list(range(1, 50)),
                "visibility": False,
            }
        ],
    )
    # Show only corners
    server.call(
        VtkModelCornersView.model_corners_prefix
        + VtkModelCornersView.model_corners_schemas_dict["visibility"]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "id": model_id,
                "block_ids": list(range(1, 13)),
                "visibility": True,
            }
        ],
    )

    # Rainbow Desaturated Map
    server.call(
        VtkModelCornersAttributeVertexView.model_corners_attribute_vertex_prefix
        + VtkModelCornersAttributeVertexView.model_corners_attribute_vertex_schemas_dict[
            "attribute"
        ]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "id": model_id,
                "block_ids": list(range(1, 13)),
                "name": "unique vertices",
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

    assert server.compare_image("model/corners/vertex_color_map_rainbow_initial.jpeg")

    # Update rainbow range via attribute
    server.call(
        VtkModelCornersAttributeVertexView.model_corners_attribute_vertex_prefix
        + VtkModelCornersAttributeVertexView.model_corners_attribute_vertex_schemas_dict[
            "attribute"
        ]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "id": model_id,
                "block_ids": list(range(1, 13)),
                "name": "unique vertices",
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

    assert server.compare_image("model/corners/vertex_color_map_rainbow.jpeg")
