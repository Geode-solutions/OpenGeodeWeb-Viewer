from opengeodeweb_microservice.schema_types import DataId
from opengeodeweb_viewer.schema_types import BlockId, ViewerId
from pathlib import Path
from opengeodeweb_microservice.schemas import Route, load_schema
from typing import List, Optional
from dataclasses_json import DataClassJsonMixin
from opengeodeweb_microservice.schemas import print_dataclass
from dataclasses import dataclass
from typing import List


@dataclass
class PickedIDS(DataClassJsonMixin):
    def __post_init__(self) -> None:
        print_dataclass(self)

    ids: List[DataId]
    viewer_id: ViewerId
    x: float
    y: float


@dataclass
class PickedIDSResponse(DataClassJsonMixin):
    def __post_init__(self) -> None:
        print_dataclass(self)

    array_ids: List[DataId]
    block_id: Optional[BlockId] = None


picked_ids_route = Route(
    schema=load_schema(Path(__file__)),
    params=PickedIDS,
    response=PickedIDSResponse,
)

__all__ = ["PickedIDS", "PickedIDSResponse", "picked_ids_route"]
