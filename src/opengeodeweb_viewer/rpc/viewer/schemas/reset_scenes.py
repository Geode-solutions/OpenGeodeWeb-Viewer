from pathlib import Path
from opengeodeweb_microservice.schemas import Route, load_schema
from dataclasses_json import DataClassJsonMixin
from opengeodeweb_microservice.schemas import print_dataclass
from dataclasses import dataclass


@dataclass
class ResetScenes(DataClassJsonMixin):
    def __post_init__(self) -> None:
        print_dataclass(self)

    pass


@dataclass
class ResetScenesResponse(DataClassJsonMixin):
    def __post_init__(self) -> None:
        print_dataclass(self)

    pass


reset_scenes_route = Route(
    schema=load_schema(Path(__file__)),
    params=ResetScenes,
    response=ResetScenesResponse,
)

__all__ = ["ResetScenes", "ResetScenesResponse", "reset_scenes_route"]
