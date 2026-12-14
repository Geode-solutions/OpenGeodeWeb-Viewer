from typing import TYPE_CHECKING

from opengeodeweb_viewer.rpc.mesh.edges.attribute.vertex.edges_attribute_vertex_protocols import (
    VtkMeshEdgesAttributeVertexView,
)
from opengeodeweb_viewer.rpc.mesh.edges.edges_protocols import VtkMeshEdgesView
from opengeodeweb_viewer.rpc.mesh.mesh_protocols import VtkMeshView
from opengeodeweb_viewer.rpc.mesh.polygons.attribute.vertex import (
    polygons_attribute_vertex_protocols,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.conftest import ServerMonitor


VtkMeshPolygonsAttributeVertexView = (
    polygons_attribute_vertex_protocols.VtkMeshPolygonsAttributeVertexView
)

# Local constants
mesh_id = "12345678901234567890123456789012"
HAT_ATTRIBUTE = {
    "name": "lambert2SG",
    "item": 0,
    "points": [0.0, 0, 0, 1.0, 1.0, 1.0, 0, 0],
    "minimum": 0.0,
    "maximum": 1.0,
}


def register_hat_with_edges(server: ServerMonitor, dataset_factory: Callable[..., str]) -> None:
    dataset_factory(data_id=mesh_id, viewable_file="hat.vtp", viewer_elements_type="polygons")
    server.create_data_viewer()
    server.call(
        VtkMeshView.mesh_prefix + VtkMeshView.mesh_schemas_dict["register"]["rpc"],
        [{"id": mesh_id, "name": "hat.vtp"}],
    )
    server.add_to_viewer(mesh_id)
    server.call(
        VtkMeshEdgesView.mesh_edges_prefix
        + VtkMeshEdgesView.mesh_edges_schemas_dict["visibility"]["rpc"],
        [{"viewer_id": "viewer_1", "id": mesh_id, "visibility": True}],
    )
    server.call(
        VtkMeshEdgesView.mesh_edges_prefix
        + VtkMeshEdgesView.mesh_edges_schemas_dict["width"]["rpc"],
        [{"viewer_id": "viewer_1", "id": mesh_id, "width": 4}],
    )


def set_edges_vertex_attribute(server: ServerMonitor, attribute: dict[str, object]) -> None:
    server.call(
        VtkMeshEdgesAttributeVertexView.mesh_edges_attribute_vertex_prefix
        + VtkMeshEdgesAttributeVertexView.mesh_edges_attribute_vertex_schemas_dict["attribute"][
            "rpc"
        ],
        [{"viewer_id": "viewer_1", "id": mesh_id, **attribute}],
    )


def set_polygons_vertex_attribute(server: ServerMonitor) -> None:
    server.call(
        VtkMeshPolygonsAttributeVertexView.mesh_polygons_attribute_vertex_prefix
        + VtkMeshPolygonsAttributeVertexView.mesh_polygons_attribute_vertex_schemas_dict[
            "attribute"
        ]["rpc"],
        [{"viewer_id": "viewer_1", "id": mesh_id, **HAT_ATTRIBUTE}],
    )
