from opengeodeweb_viewer.schema_types import BlockId, ViewerId
from opengeodeweb_microservice.schema_types import DataId
from pathlib import Path
from opengeodeweb_microservice.schemas import Route, load_schema
from dataclasses_json import DataClassJsonMixin
from opengeodeweb_microservice.schemas import print_dataclass
from dataclasses import dataclass


@dataclass
class GetBlocksBounds(DataClassJsonMixin):
    def __post_init__(self) -> None:
        print_dataclass(self)

    block_ids: list[BlockId]
    id: DataId
    viewer_id: ViewerId


@dataclass
class GetBlocksBoundsResponse(DataClassJsonMixin):
    def __post_init__(self) -> None:
        print_dataclass(self)

    bounds: list[float]


get_blocks_bounds_route = Route(
    schema=load_schema(Path(__file__)),
    params=GetBlocksBounds,
    response=GetBlocksBoundsResponse,
)

__all__ = ["GetBlocksBounds", "GetBlocksBoundsResponse", "get_blocks_bounds_route"]
