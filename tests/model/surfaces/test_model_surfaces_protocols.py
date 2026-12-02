# Standard library imports

# Third party imports
from typing import TYPE_CHECKING

from opengeodeweb_viewer.rpc.model.surfaces.model_surfaces_protocols import (
    VtkModelSurfacesView,
)
from opengeodeweb_viewer.rpc.viewer.viewer_protocols import VtkViewerView

# Local application imports
from tests.model.test_model_protocols import test_register_model_cube

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.conftest import ServerMonitor

# Local constants
model_id = "12345678901234567890123456789012"


def test_surfaces_polygons_visibility(
    server: ServerMonitor, dataset_factory: Callable[..., str]
) -> None:

    test_register_model_cube(server, dataset_factory)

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
    assert server.compare_image("model/cube_visibility_false.jpeg")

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

    assert server.compare_image("model/surfaces/visibility.jpeg")


def test_surfaces_polygons_color(
    server: ServerMonitor, dataset_factory: Callable[..., str]
) -> None:

    test_surfaces_polygons_visibility(server, dataset_factory)

    server.call(
        VtkModelSurfacesView.model_surfaces_prefix
        + VtkModelSurfacesView.model_surfaces_schemas_dict["color"]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "id": model_id,
                "block_ids": list(range(36, 47)),
                "color_mode": "constant",
                "color": {"red": 255, "green": 0, "blue": 0, "alpha": 0.5},
            }
        ],
    )
    assert server.compare_image("model/surfaces/color.jpeg")


def test_surfaces_polygons_random_color(
    server: ServerMonitor, dataset_factory: Callable[..., str]
) -> None:

    test_surfaces_polygons_visibility(server, dataset_factory)

    server.call(
        VtkModelSurfacesView.model_surfaces_prefix
        + VtkModelSurfacesView.model_surfaces_schemas_dict["color"]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "id": model_id,
                "block_ids": list(range(36, 47)),
                "color_mode": "random",
            }
        ],
    )
    assert server.compare_image("model/surfaces/random_color.jpeg")


def test_surfaces_polygons_random_collection_id(
    server: ServerMonitor, dataset_factory: Callable[..., str]
) -> None:

    test_surfaces_polygons_visibility(server, dataset_factory)

    server.call(
        VtkModelSurfacesView.model_surfaces_prefix
        + VtkModelSurfacesView.model_surfaces_schemas_dict["color"]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "id": model_id,
                "block_ids": list(range(36, 47)),
                "color_mode": "random",
                "collection_id": "00000000-0000-0000-0000-000000000001",
            }
        ],
    )
    result = server.get_result(
        VtkModelSurfacesView.model_surfaces_prefix
        + VtkModelSurfacesView.model_surfaces_schemas_dict["color"]["rpc"]
    )
    colors = [surface["color"] for surface in result["colors"]]
    assert len(colors) == 11
    assert all(color == colors[0] for color in colors)


def test_surfaces_clipping_plane(
    server: ServerMonitor, dataset_factory: Callable[..., str]
) -> None:

    test_surfaces_polygons_visibility(server, dataset_factory)

    server.call(
        VtkViewerView.viewer_prefix + VtkViewerView.viewer_schemas_dict["clipping_planes"]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "ids": [model_id],
                "planes": [
                    {
                        "origin": [5.0, 5.0, 5.0],
                        "normal": [1.0, 1.0, 1.0],
                    }
                ],
            }
        ],
    )
    assert server.compare_image("model/surfaces/clipping_plane.jpeg")


def test_surfaces_shrink(server: ServerMonitor, dataset_factory: Callable[..., str]) -> None:

    test_surfaces_polygons_visibility(server, dataset_factory)

    server.call(
        VtkViewerView.viewer_prefix + VtkViewerView.viewer_schemas_dict["shrink"]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "ids": [model_id],
                "shrink_factor": 0.8,
            }
        ],
    )
    assert server.compare_image("model/surfaces/shrink.jpeg")
