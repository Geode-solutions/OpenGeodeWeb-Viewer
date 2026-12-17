from opengeodeweb_viewer.schema_types import ViewerId
from pathlib import Path
from opengeodeweb_microservice.schemas import Route, load_schema
from dataclasses_json import DataClassJsonMixin
from opengeodeweb_microservice.schemas import print_dataclass
from dataclasses import dataclass


@dataclass
class DeleteViewer(DataClassJsonMixin):
    def __post_init__(self) -> None:
        print_dataclass(self)

    viewer_id: ViewerId


@dataclass
class DeleteViewerResponse(DataClassJsonMixin):
    def __post_init__(self) -> None:
        print_dataclass(self)

    pass


delete_viewer_route = Route(
    schema=load_schema(Path(__file__)),
    params=DeleteViewer,
    response=DeleteViewerResponse,
)

__all__ = ["DeleteViewer", "DeleteViewerResponse", "delete_viewer_route"]
