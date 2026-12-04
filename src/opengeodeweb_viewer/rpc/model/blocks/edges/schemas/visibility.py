from opengeodeweb_viewer.schema_types import BlockIds, ViewerId, Visibility as VisibilityType
from opengeodeweb_microservice.schema_types import DataId
from pathlib import Path
from opengeodeweb_microservice.schemas import Route, load_schema
from dataclasses_json import DataClassJsonMixin
from opengeodeweb_microservice.schemas import print_dataclass
from dataclasses import dataclass


@dataclass
class Visibility(DataClassJsonMixin):
    def __post_init__(self) -> None:
        print_dataclass(self)

    block_ids: BlockIds
    id: DataId
    viewer_id: ViewerId
    visibility: VisibilityType


@dataclass
class VisibilityResponse(DataClassJsonMixin):
    def __post_init__(self) -> None:
        print_dataclass(self)

    pass


visibility_route = Route(
    schema=load_schema(Path(__file__)),
    params=Visibility,
    response=VisibilityResponse,
)

__all__ = ["Visibility", "VisibilityResponse", "visibility_route"]
