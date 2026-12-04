# Standard library imports
from pathlib import Path

# Third party imports
from opengeodeweb_microservice.schemas import get_schemas_dict

# Local application imports
from opengeodeweb_viewer.rpc.mesh.mesh_protocols import VtkMeshView
from opengeodeweb_viewer.typed_rpc import typed_rpc

from . import schemas


class VtkMeshPolyhedraView(VtkMeshView):
    mesh_polyhedra_prefix = "opengeodeweb_viewer.mesh.polyhedra."
    mesh_polyhedra_schemas_dict = get_schemas_dict(Path(__file__).parent / "schemas")

    def __init__(self) -> None:
        super().__init__()

    @typed_rpc(mesh_polyhedra_prefix, schemas.visibility_route)
    def set_mesh_polyhedra_visibility(
        self, params: schemas.Visibility
    ) -> schemas.VisibilityResponse:
        self.set_visibility(params.viewer_id, params.id, visibility=params.visibility)
        return schemas.VisibilityResponse()

    @typed_rpc(mesh_polyhedra_prefix, schemas.color_route)
    def set_mesh_polyhedra_color(self, params: schemas.Color) -> schemas.ColorResponse:
        color = params.color
        self.set_color(params.viewer_id, params.id, color)
        return schemas.ColorResponse()

    @typed_rpc(mesh_polyhedra_prefix, schemas.opacity_route)
    def set_mesh_polyhedra_opacity(self, params: schemas.Opacity) -> schemas.OpacityResponse:
        self.set_opacity(params.viewer_id, params.id, params.opacity)
        return schemas.OpacityResponse()
