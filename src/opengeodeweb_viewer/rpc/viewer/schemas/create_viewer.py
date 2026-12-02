from opengeodeweb_viewer.schema_types import ViewerId
from pathlib import Path
from opengeodeweb_microservice.schemas import Route, load_schema
from dataclasses_json import DataClassJsonMixin
from opengeodeweb_microservice.schemas import print_dataclass
from dataclasses import dataclass


@dataclass
class CreateViewer(DataClassJsonMixin):
    def __post_init__(self) -> None:
        print_dataclass(self)

    viewer_id: ViewerId


@dataclass
class CreateViewerResponse(DataClassJsonMixin):
    def __post_init__(self) -> None:
        print_dataclass(self)

    view_id: str


create_viewer_route = Route(
    schema=load_schema(Path(__file__)),
    params=CreateViewer,
    response=CreateViewerResponse,
)

__all__ = ["CreateViewer", "CreateViewerResponse", "create_viewer_route"]
