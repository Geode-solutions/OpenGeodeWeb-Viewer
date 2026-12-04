# Standard library imports

# Third party imports
from typing import TYPE_CHECKING

from opengeodeweb_viewer.rpc.model.corners.model_corners_protocols import (
    VtkModelCornersView,
)

# Local application imports
from tests.model.test_model_protocols import test_register_model_cube

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.conftest import ServerMonitor

# Local constants
model_id = "12345678901234567890123456789012"


def test_corners_points_visibility(
    server: ServerMonitor, dataset_factory: Callable[..., str]
) -> None:

    test_register_model_cube(server, dataset_factory)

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
    assert server.compare_image("model/cube_visibility_false.jpeg")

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
    assert server.compare_image("model/corners/visibility.jpeg")


def test_corners_points_color(server: ServerMonitor, dataset_factory: Callable[..., str]) -> None:

    test_corners_points_visibility(server, dataset_factory)

    server.call(
        VtkModelCornersView.model_corners_prefix
        + VtkModelCornersView.model_corners_schemas_dict["color"]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "id": model_id,
                "block_ids": list(range(1, 13)),
                "color_mode": "constant",
                "color": {"red": 255, "green": 0, "blue": 0, "alpha": 1.0},
            }
        ],
    )
    assert server.compare_image("model/corners/color.jpeg")


def test_corners_points_random_color(
    server: ServerMonitor, dataset_factory: Callable[..., str]
) -> None:

    test_corners_points_visibility(server, dataset_factory)

    server.call(
        VtkModelCornersView.model_corners_prefix
        + VtkModelCornersView.model_corners_schemas_dict["color"]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "id": model_id,
                "block_ids": list(range(1, 13)),
                "color_mode": "random",
            }
        ],
    )
    assert server.compare_image("model/corners/random_color.jpeg")
