from opengeodeweb_microservice.schema_types import DataId
from opengeodeweb_viewer.schema_types import Opacity
from pathlib import Path
from opengeodeweb_microservice.schemas import Route, load_schema
from dataclasses_json import DataClassJsonMixin
from opengeodeweb_microservice.schemas import print_dataclass
from dataclasses import dataclass


@dataclass
class MapState(DataClassJsonMixin):
    def __post_init__(self) -> None:
        print_dataclass(self)

    crop: bool
    map: str
    opacity: Opacity
    visible: bool


@dataclass
class Map(DataClassJsonMixin):
    def __post_init__(self) -> None:
        print_dataclass(self)

    map: str
    sources: list[str]


@dataclass
class ApplyBasemap(DataClassJsonMixin):
    def __post_init__(self) -> None:
        print_dataclass(self)

    columns: int
    id: DataId
    layers: list[MapState]
    maps: list[Map]
    rows: int
    attribution: str | None = None
    detail_of: str | None = None


@dataclass
class ApplyBasemapResponse(DataClassJsonMixin):
    def __post_init__(self) -> None:
        print_dataclass(self)

    pass


apply_basemap_route = Route(
    schema=load_schema(Path(__file__)),
    params=ApplyBasemap,
    response=ApplyBasemapResponse,
)

__all__ = ["MapState", "Map", "ApplyBasemap", "ApplyBasemapResponse", "apply_basemap_route"]
