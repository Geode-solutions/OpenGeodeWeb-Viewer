# Standard library imports

# Third party imports
from typing import TYPE_CHECKING

from opengeodeweb_viewer.rpc.mesh.mesh_protocols import VtkMeshView
from opengeodeweb_viewer.rpc.mesh.points.points_protocols import (
    VtkMeshPointsView,
)

# Local application imports
from tests.mesh.test_mesh_protocols import test_register_mesh

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.conftest import ServerMonitor


def test_points_visibility(server: ServerMonitor, dataset_factory: Callable[..., str]) -> None:
    mesh_id = "12345678901234567890123456789012"
    test_register_mesh(server, dataset_factory)

    server.call(
        VtkMeshPointsView.mesh_points_prefix
        + VtkMeshPointsView.mesh_points_schemas_dict["visibility"]["rpc"],
        [{"viewer_id": "viewer_1", "id": mesh_id, "visibility": True}],
    )
    assert server.compare_image("mesh/points/visibility.jpeg")


def test_points_size(server: ServerMonitor, dataset_factory: Callable[..., str]) -> None:
    mesh_id = "12345678901234567890123456789012"
    test_points_visibility(server, dataset_factory)

    server.call(
        VtkMeshPointsView.mesh_points_prefix
        + VtkMeshPointsView.mesh_points_schemas_dict["size"]["rpc"],
        [{"viewer_id": "viewer_1", "id": mesh_id, "size": 15}],
    )
    assert server.compare_image("mesh/points/size.jpeg")


def test_points_color(server: ServerMonitor, dataset_factory: Callable[..., str]) -> None:
    mesh_id = "12345678901234567890123456789012"
    test_points_size(server, dataset_factory)

    server.call(
        VtkMeshPointsView.mesh_points_prefix
        + VtkMeshPointsView.mesh_points_schemas_dict["color"]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "id": mesh_id,
                "color": {"red": 255, "green": 0, "blue": 0, "alpha": 1},
            }
        ],
    )
    assert server.compare_image("mesh/points/color.jpeg")


def test_points_with_point_set(server: ServerMonitor, dataset_factory: Callable[..., str]) -> None:
    mesh_id = "00000000000000000000000044556677"

    dataset_factory(data_id=mesh_id, viewable_file="points.vtp", viewer_elements_type="points")
    server.create_data_viewer()
    server.call(
        VtkMeshView.mesh_prefix + VtkMeshView.mesh_schemas_dict["register"]["rpc"],
        [{"id": mesh_id, "name": "points.vtp"}],
    )
    server.add_to_viewer(mesh_id)
    assert server.compare_image("mesh/points/register_point_set.jpeg")

    server.call(
        VtkMeshPointsView.mesh_points_prefix
        + VtkMeshPointsView.mesh_points_schemas_dict["size"]["rpc"],
        [{"viewer_id": "viewer_1", "id": mesh_id, "size": 10}],
    )
    assert server.compare_image("mesh/points/point_set_size.jpeg")

    server.call(
        VtkMeshPointsView.mesh_points_prefix
        + VtkMeshPointsView.mesh_points_schemas_dict["color"]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "id": mesh_id,
                "color": {"red": 255, "green": 0, "blue": 0, "alpha": 1.0},
            }
        ],
    )
    assert server.compare_image("mesh/points/point_set_color.jpeg")

    server.call(
        VtkMeshPointsView.mesh_points_prefix
        + VtkMeshPointsView.mesh_points_schemas_dict["visibility"]["rpc"],
        [{"viewer_id": "viewer_1", "id": mesh_id, "visibility": False}],
    )
    assert server.compare_image("mesh/points/point_set_visibility.jpeg")


def test_points_color_is_per_viewer(
    server: ServerMonitor, dataset_factory: Callable[..., str]
) -> None:
    mesh_id = "12345678901234567890123456789012"
    test_points_size(server, dataset_factory)
    server.create_data_viewer("viewer_2")
    server.add_to_viewer(mesh_id, "viewer_2")
    for name, value in (("visibility", True), ("size", 15)):
        server.call(
            VtkMeshPointsView.mesh_points_prefix
            + VtkMeshPointsView.mesh_points_schemas_dict[name]["rpc"],
            [{"viewer_id": "viewer_2", "id": mesh_id, name: value}],
        )

    server.call(
        VtkMeshPointsView.mesh_points_prefix
        + VtkMeshPointsView.mesh_points_schemas_dict["color"]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "id": mesh_id,
                "color": {"red": 255, "green": 0, "blue": 0, "alpha": 1},
            }
        ],
    )
    assert server.compare_image("mesh/points/color.jpeg", "viewer_1")
    assert server.compare_image("mesh/points/size.jpeg", "viewer_2")
