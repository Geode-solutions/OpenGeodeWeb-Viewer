# Standard library imports

# Third party imports
from typing import TYPE_CHECKING

from opengeodeweb_viewer.rpc.mesh.polygons.polygons_protocols import VtkMeshPolygonsView
from opengeodeweb_viewer.rpc.viewer.viewer_protocols import VtkViewerView

# Local application imports
from tests.mesh.test_mesh_protocols import test_register_mesh

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.conftest import ServerMonitor

# Local constants
mesh_id = "12345678901234567890123456789012"


def test_polygons_color(server: ServerMonitor, dataset_factory: Callable[..., str]) -> None:

    test_register_mesh(server, dataset_factory)

    server.call(
        VtkMeshPolygonsView.mesh_polygons_prefix
        + VtkMeshPolygonsView.mesh_polygons_schemas_dict["color"]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "id": mesh_id,
                "color": {"red": 255, "green": 0, "blue": 0, "alpha": 1.0},
            }
        ],
    )
    assert server.compare_image("mesh/polygons/color.jpeg")


def test_polygons_visibility(server: ServerMonitor, dataset_factory: Callable[..., str]) -> None:

    test_register_mesh(server, dataset_factory)

    server.call(
        VtkMeshPolygonsView.mesh_polygons_prefix
        + VtkMeshPolygonsView.mesh_polygons_schemas_dict["visibility"]["rpc"],
        [{"viewer_id": "viewer_1", "id": mesh_id, "visibility": False}],
    )
    assert server.compare_image("mesh/polygons/visibility.jpeg")


def test_polygons_clipping_plane(
    server: ServerMonitor, dataset_factory: Callable[..., str]
) -> None:

    test_register_mesh(server, dataset_factory)

    server.call(
        VtkViewerView.viewer_prefix + VtkViewerView.viewer_schemas_dict["clipping_planes"]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "ids": [mesh_id],
                "planes": [
                    {
                        "origin": [0.0, 2.5, 0.0],
                        "normal": [1.0, 0.0, 1.0],
                    }
                ],
            }
        ],
    )
    assert server.compare_image("mesh/polygons/clipping_plane.jpeg")


def test_polygons_shrink(server: ServerMonitor, dataset_factory: Callable[..., str]) -> None:

    test_register_mesh(server, dataset_factory)

    server.call(
        VtkViewerView.viewer_prefix + VtkViewerView.viewer_schemas_dict["shrink"]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "ids": [mesh_id],
                "shrink_factor": 0.8,
            }
        ],
    )
    assert server.compare_image("mesh/polygons/shrink.jpeg")


def test_polygons_opacity(server: ServerMonitor, dataset_factory: Callable[..., str]) -> None:

    test_register_mesh(server, dataset_factory)

    server.call(
        VtkMeshPolygonsView.mesh_polygons_prefix
        + VtkMeshPolygonsView.mesh_polygons_schemas_dict["opacity"]["rpc"],
        [{"viewer_id": "viewer_1", "id": mesh_id, "opacity": 0.5}],
    )
    assert server.compare_image("mesh/polygons/opacity.jpeg")
