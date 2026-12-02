# Standard library imports
from pathlib import Path

# Third party imports
from opengeodeweb_microservice.schemas import get_schemas_dict

# Local application imports
from opengeodeweb_viewer.rpc.mesh.mesh_protocols import VtkMeshView
from opengeodeweb_viewer.typed_rpc import typed_rpc

from . import schemas


class VtkMeshPointsAttributeVertexView(VtkMeshView):
    mesh_points_attribute_vertex_prefix = "opengeodeweb_viewer.mesh.points.attribute.vertex."
    mesh_points_attribute_vertex_schemas_dict = get_schemas_dict(Path(__file__).parent / "schemas")

    def __init__(self) -> None:
        super().__init__()

    @typed_rpc(mesh_points_attribute_vertex_prefix, schemas.attribute_route)
    def set_mesh_points_vertex_attribute(
        self, params: schemas.Attribute
    ) -> schemas.AttributeResponse:
        if self.get_viewer_data(params.id).viewer_elements_type == "points":
            self.display_attribute_on_vertices(params.viewer_id, params.id, params)
        else:
            self.display_attribute_on_points(params.viewer_id, params.id, params)
        return schemas.AttributeResponse()
