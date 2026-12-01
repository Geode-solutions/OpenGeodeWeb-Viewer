from opengeodeweb_microservice.schema_types import DataId
from opengeodeweb_viewer.schema_types import SceneId
from pathlib import Path
from opengeodeweb_microservice.schemas import Route, load_schema
from dataclasses_json import DataClassJsonMixin
from opengeodeweb_microservice.schemas import print_dataclass
from dataclasses import dataclass


@dataclass
class RemoveFromScene(DataClassJsonMixin):
    def __post_init__(self) -> None:
        print_dataclass(self)

    id: DataId
    scene_id: SceneId


@dataclass
class RemoveFromSceneResponse(DataClassJsonMixin):
    def __post_init__(self) -> None:
        print_dataclass(self)

    pass


remove_from_scene_route = Route(
    schema=load_schema(Path(__file__)),
    params=RemoveFromScene,
    response=RemoveFromSceneResponse,
)

__all__ = ["RemoveFromScene", "RemoveFromSceneResponse", "remove_from_scene_route"]
