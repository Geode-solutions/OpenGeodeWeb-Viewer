# Standard library imports
from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from opengeodeweb_viewer.schema_types import ColorRGB

RGB_MAX = 255

# A color as VTK takes it: channels from 0 to 1
Rgb = tuple[float, float, float]


def vtk_rgb(color: ColorRGB) -> Rgb:
    return (color.red / RGB_MAX, color.green / RGB_MAX, color.blue / RGB_MAX)
