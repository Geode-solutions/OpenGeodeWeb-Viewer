from pathlib import Path
from opengeodeweb_microservice.schemas import Route, load_schema
from dataclasses_json import DataClassJsonMixin
from opengeodeweb_microservice.schemas import print_dataclass
from dataclasses import dataclass
from typing import Optional


@dataclass
class Render(DataClassJsonMixin):
    def __post_init__(self) -> None:
        print_dataclass(self)

    scene_id: Optional[str] = None


@dataclass
class RenderResponse(DataClassJsonMixin):
    def __post_init__(self) -> None:
        print_dataclass(self)

    pass


render_route = Route(
    schema=load_schema(Path(__file__)),
    params=Render,
    response=RenderResponse,
)

__all__ = ["Render", "RenderResponse", "render_route"]
