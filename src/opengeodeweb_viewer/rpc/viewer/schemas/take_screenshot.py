from opengeodeweb_viewer.schema_types import Filename, ViewerId
from pathlib import Path
from opengeodeweb_microservice.schemas import Route, load_schema
from typing import Any
from dataclasses_json import DataClassJsonMixin
from opengeodeweb_microservice.schemas import print_dataclass
from enum import Enum
from dataclasses import dataclass
from typing import Optional


class OutputExtension(Enum):
    JPG = "jpg"
    PNG = "png"


@dataclass
class TakeScreenshot(DataClassJsonMixin):
    def __post_init__(self) -> None:
        print_dataclass(self)

    filename: Filename
    include_background: bool
    output_extension: OutputExtension
    viewer_id: ViewerId
    height: Optional[int] = None
    width: Optional[int] = None


@dataclass
class TakeScreenshotResponse(DataClassJsonMixin):
    def __post_init__(self) -> None:
        print_dataclass(self)

    blob: Any
    """Image file content, sent as binary"""


take_screenshot_route = Route(
    schema=load_schema(Path(__file__)),
    params=TakeScreenshot,
    response=TakeScreenshotResponse,
)

__all__ = ["TakeScreenshot", "TakeScreenshotResponse", "take_screenshot_route"]
