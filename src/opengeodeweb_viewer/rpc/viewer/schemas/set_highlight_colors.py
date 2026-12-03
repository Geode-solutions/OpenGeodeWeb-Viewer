from opengeodeweb_viewer.schema_types import ColorRGB
from pathlib import Path
from opengeodeweb_microservice.schemas import Route, load_schema
from dataclasses_json import DataClassJsonMixin
from opengeodeweb_microservice.schemas import print_dataclass
from dataclasses import dataclass


@dataclass
class SetHighlightColors(DataClassJsonMixin):
    def __post_init__(self) -> None:
        print_dataclass(self)

    color: ColorRGB
    corners_color: ColorRGB
    lines_color: ColorRGB
    outline_color: ColorRGB
    surfaces_color: ColorRGB


@dataclass
class SetHighlightColorsResponse(DataClassJsonMixin):
    def __post_init__(self) -> None:
        print_dataclass(self)

    pass


set_highlight_colors_route = Route(
    schema=load_schema(Path(__file__)),
    params=SetHighlightColors,
    response=SetHighlightColorsResponse,
)

__all__ = ["ColorRGB", "ColorRGB", "ColorRGB", "ColorRGB", "ColorRGB", "SetHighlightColors", "SetHighlightColorsResponse", "set_highlight_colors_route"]
