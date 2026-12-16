from opengeodeweb_viewer.schema_types import ViewerId
from pathlib import Path
from opengeodeweb_microservice.schemas import Route, load_schema
from dataclasses_json import DataClassJsonMixin
from opengeodeweb_microservice.schemas import print_dataclass
from dataclasses import dataclass


@dataclass
class Ruler(DataClassJsonMixin):
    def __post_init__(self) -> None:
        print_dataclass(self)

    points: list[list[float]]
    viewer_id: ViewerId


@dataclass
class RulerResponse(DataClassJsonMixin):
    def __post_init__(self) -> None:
        print_dataclass(self)

    distance: float
    point1: list[float]
    point2: list[float] | None = None


ruler_route = Route(
    schema=load_schema(Path(__file__)),
    params=Ruler,
    response=RulerResponse,
)

__all__ = ["Ruler", "RulerResponse", "ruler_route"]
