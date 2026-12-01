from opengeodeweb_viewer.schema_types import SceneId
from pathlib import Path
from opengeodeweb_microservice.schemas import Route, load_schema
from dataclasses_json import DataClassJsonMixin
from opengeodeweb_microservice.schemas import print_dataclass
from dataclasses import dataclass


@dataclass
class CreateScene(DataClassJsonMixin):
    def __post_init__(self) -> None:
        print_dataclass(self)

    scene_id: SceneId


@dataclass
class CreateSceneResponse(DataClassJsonMixin):
    def __post_init__(self) -> None:
        print_dataclass(self)

    view_id: str


create_scene_route = Route(
    schema=load_schema(Path(__file__)),
    params=CreateScene,
    response=CreateSceneResponse,
)

__all__ = ["CreateScene", "CreateSceneResponse", "create_scene_route"]
