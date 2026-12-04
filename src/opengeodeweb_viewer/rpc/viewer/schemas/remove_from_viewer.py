from opengeodeweb_microservice.schema_types import DataId
from opengeodeweb_viewer.schema_types import ViewerId
from pathlib import Path
from opengeodeweb_microservice.schemas import Route, load_schema
from dataclasses_json import DataClassJsonMixin
from opengeodeweb_microservice.schemas import print_dataclass
from dataclasses import dataclass


@dataclass
class RemoveFromViewer(DataClassJsonMixin):
    def __post_init__(self) -> None:
        print_dataclass(self)

    id: DataId
    viewer_id: ViewerId


@dataclass
class RemoveFromViewerResponse(DataClassJsonMixin):
    def __post_init__(self) -> None:
        print_dataclass(self)

    pass


remove_from_viewer_route = Route(
    schema=load_schema(Path(__file__)),
    params=RemoveFromViewer,
    response=RemoveFromViewerResponse,
)

__all__ = ["RemoveFromViewer", "RemoveFromViewerResponse", "remove_from_viewer_route"]
