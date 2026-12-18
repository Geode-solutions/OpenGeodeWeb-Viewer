from opengeodeweb_microservice.schema_types import DataId
from pathlib import Path
from opengeodeweb_microservice.schemas import Route, load_schema
from dataclasses_json import DataClassJsonMixin
from opengeodeweb_microservice.schemas import print_dataclass
from dataclasses import dataclass


@dataclass
class DisplayCRS(DataClassJsonMixin):
    def __post_init__(self) -> None:
        print_dataclass(self)

    crs_name: str
    dimension: int
    id: DataId


@dataclass
class DisplayCRSResponse(DataClassJsonMixin):
    def __post_init__(self) -> None:
        print_dataclass(self)

    pass


display_crs_route = Route(
    schema=load_schema(Path(__file__)),
    params=DisplayCRS,
    response=DisplayCRSResponse,
)

__all__ = ["DisplayCRS", "DisplayCRSResponse", "display_crs_route"]
