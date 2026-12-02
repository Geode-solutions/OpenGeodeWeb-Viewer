from opengeodeweb_viewer.schema_types import BlockId, ViewerId
from pathlib import Path
from opengeodeweb_microservice.schemas import Route, load_schema
from typing import List, Optional
from dataclasses_json import DataClassJsonMixin
from opengeodeweb_microservice.schemas import print_dataclass
from dataclasses import dataclass


@dataclass
class PickColormap(DataClassJsonMixin):
    def __post_init__(self) -> None:
        print_dataclass(self)

    viewer_id: ViewerId
    x: float
    y: float


@dataclass
class PickColormapResponse(DataClassJsonMixin):
    def __post_init__(self) -> None:
        print_dataclass(self)

    block_ids: Optional[List[BlockId]] = None
    data_id: Optional[str] = None


pick_colormap_route = Route(
    schema=load_schema(Path(__file__)),
    params=PickColormap,
    response=PickColormapResponse,
)

__all__ = ["PickColormap", "PickColormapResponse", "pick_colormap_route"]
