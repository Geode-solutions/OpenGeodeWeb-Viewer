# Standard library imports
from pathlib import Path

# Third party imports
from opengeodeweb_microservice.schemas import get_schemas_dict

# Local application imports
from opengeodeweb_viewer.rpc.model.model_protocols import VtkModelView
from opengeodeweb_viewer.typed_rpc import typed_rpc

from . import schemas


class VtkModelBlocksAttributePolyhedronView(VtkModelView):
    model_blocks_attribute_polyhedron_prefix = (
        "opengeodeweb_viewer.model.blocks.attribute.polyhedron."
    )
    model_blocks_attribute_polyhedron_schemas_dict = get_schemas_dict(
        Path(__file__).parent / "schemas"
    )

    def __init__(self) -> None:
        super().__init__()

    @typed_rpc(model_blocks_attribute_polyhedron_prefix, schemas.attribute_route)
    def set_model_blocks_polyhedron_attribute(
        self, params: schemas.Attribute
    ) -> schemas.AttributeResponse:
        self.display_attribute_on_cells(params.viewer_id, params.id, params.block_ids, params)
        return schemas.AttributeResponse()
