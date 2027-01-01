# Standard library imports
from pathlib import Path
from typing import TYPE_CHECKING

# Third party imports
from opengeodeweb_microservice.schemas import get_schemas_dict

from opengeodeweb_viewer.typed_rpc import typed_rpc

# Local application imports
from opengeodeweb_viewer.vtk_protocol import VtkView

from . import schemas

if TYPE_CHECKING:
    from opengeodeweb_viewer.rpc.image.image_protocols import VtkImageView
    from opengeodeweb_viewer.rpc.mesh.mesh_protocols import VtkMeshView
    from opengeodeweb_viewer.rpc.model.model_protocols import VtkModelView


class VtkGenericView(VtkView):
    generic_prefix = "opengeodeweb_viewer.generic."
    generic_schemas_dict = get_schemas_dict(Path(__file__).parent / "schemas")

    def __init__(
        self,
        image_protocols: VtkImageView,
        mesh_protocols: VtkMeshView,
        model_protocols: VtkModelView,
    ) -> None:
        super().__init__()
        self.image_protocols = image_protocols
        self.mesh_protocols = mesh_protocols
        self.model_protocols = model_protocols

    @typed_rpc(generic_prefix, schemas.register_route)
    def register(self, params: schemas.Register) -> schemas.RegisterResponse:
        data_id = params.id
        specific_params = {"id": data_id, "name": params.name}
        viewer_object_type = self.get_viewer_data(data_id).viewer_object_type
        if viewer_object_type == "image":
            self.image_protocols.register_image(specific_params)
        elif viewer_object_type == "mesh":
            self.mesh_protocols.register_mesh(specific_params)
        elif viewer_object_type == "model":
            self.model_protocols.register_model(specific_params)
        return schemas.RegisterResponse()

    @typed_rpc(generic_prefix, schemas.deregister_route)
    def deregister(self, params: schemas.Deregister) -> schemas.DeregisterResponse:
        data_id = params.id
        specific_params = {"id": data_id}
        viewer_object_type = self.get_viewer_data(data_id).viewer_object_type
        if viewer_object_type == "image":
            self.image_protocols.deregister_image(specific_params)
        elif viewer_object_type == "mesh":
            self.mesh_protocols.deregister_mesh(specific_params)
        elif viewer_object_type == "model":
            self.model_protocols.deregister_model(specific_params)
        return schemas.DeregisterResponse()

    @typed_rpc(generic_prefix, schemas.display_crs_route)
    def display_crs(self, params: schemas.DisplayCRS) -> schemas.DisplayCRSResponse:
        pipeline = self.get_vtk_pipeline(params.id)
        if pipeline.display_crs(params.dimension, params.crs_name):
            self.follow_source_points(pipeline)
            for viewer in self.get_viewers().values():
                if params.id in viewer.objects:
                    self.mark_basemaps_dirty([params.id], viewer)
        return schemas.DisplayCRSResponse()
