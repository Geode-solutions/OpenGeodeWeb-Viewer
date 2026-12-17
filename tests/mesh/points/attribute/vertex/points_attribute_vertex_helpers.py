from typing import TYPE_CHECKING

from opengeodeweb_viewer.rpc.mesh.mesh_protocols import VtkMeshView
from opengeodeweb_viewer.rpc.mesh.points.attribute.vertex.points_attribute_vertex_protocols import (
    VtkMeshPointsAttributeVertexView,
)
from opengeodeweb_viewer.rpc.mesh.points.points_protocols import VtkMeshPointsView

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.conftest import ServerMonitor


# Local constants
mesh_id = "12345678901234567890123456789012"


def display_points_attribute(
    server: ServerMonitor,
    dataset_factory: Callable[..., str],
    viewable_file: str,
    viewer_elements_type: str,
    attribute: dict[str, object],
) -> None:
    dataset_factory(
        data_id=mesh_id,
        viewable_file=viewable_file,
        viewer_elements_type=viewer_elements_type,
    )
    server.create_data_viewer()
    server.call(
        VtkMeshView.mesh_prefix + VtkMeshView.mesh_schemas_dict["register"]["rpc"],
        [{"id": mesh_id, "name": viewable_file}],
    )
    server.add_to_viewer(mesh_id)
    server.call(
        VtkMeshPointsView.mesh_points_prefix
        + VtkMeshPointsView.mesh_points_schemas_dict["visibility"]["rpc"],
        [{"viewer_id": "viewer_1", "id": mesh_id, "visibility": True}],
    )
    server.call(
        VtkMeshPointsView.mesh_points_prefix
        + VtkMeshPointsView.mesh_points_schemas_dict["size"]["rpc"],
        [{"viewer_id": "viewer_1", "id": mesh_id, "size": 15}],
    )
    server.call(
        VtkMeshPointsAttributeVertexView.mesh_points_attribute_vertex_prefix
        + VtkMeshPointsAttributeVertexView.mesh_points_attribute_vertex_schemas_dict["attribute"][
            "rpc"
        ],
        [{"viewer_id": "viewer_1", "id": mesh_id, **attribute}],
    )
