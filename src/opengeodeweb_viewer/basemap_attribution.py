"""The credit of the basemaps a viewer shows, drawn in its screenshots."""

from __future__ import annotations

# Standard library imports
from contextlib import contextmanager
from itertools import product
from math import ceil
from typing import TYPE_CHECKING

# Third party imports
import numpy as np
import vtkmodules.vtkRenderingFreeType  # noqa: F401 registers the text renderer
from vtkmodules.vtkRenderingCore import vtkTextActor, vtkTextProperty, vtkTextRenderer

# Local application imports
from opengeodeweb_viewer.basemap_pipeline import is_draped, viewer_basemaps

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping

    from vtkmodules.vtkRenderingCore import vtkActor, vtkRenderer

    from opengeodeweb_viewer.viewer import Viewer, ViewerObject
    from opengeodeweb_viewer.vtk_pipeline import BasemapState, VtkPipeline

# The Back joins the credits of the sources of a basemap with it
SEPARATOR = " | "
# In pixels, whatever the resolution of the window
FONT_RATIO = 0.015
MIN_FONT_PIXELS = 10
# A credit too tall for its image shrinks down to it: smaller, no text is legible
MIN_LEGIBLE_PIXELS = 6
# VTK font sizes are in points
POINTS_PER_INCH = 72
# Clear of the orientation marker, in the right 20%
WIDTH_RATIO = 0.75
BACKING_OPACITY = 0.75
# Around the text, relative to its font: some glyphs start left of their origin
PADDING_RATIO = 0.1
# VTK extends the backing by as many pixels
MIN_PADDING = 2


def shown_attribution(database: Mapping[str, VtkPipeline], viewer: Viewer) -> str:
    """The credits of the basemaps in the image of a viewer, empty when it shows none.
    Read from its actors: refresh the basemaps of the viewer first."""
    shown = [
        basemap
        for data_id, basemap in viewer_basemaps(database, viewer)
        if _in_image(viewer, viewer.objects[data_id], basemap)
    ]
    # The base first, then its detail
    shown.sort(key=lambda basemap: basemap.detail_of is not None)
    sources = [credit for basemap in shown for credit in basemap.attribution.split(SEPARATOR)]
    return SEPARATOR.join(dict.fromkeys(credit for credit in sources if credit.strip()))


def _in_image(viewer: Viewer, viewer_object: ViewerObject, basemap: BasemapState) -> bool:
    draped = is_draped(basemap, viewer_object, viewer)
    flat_has_pixels = basemap.around_has_pixels if draped else basemap.has_pixels
    # The flat map and its drape are empty, hide, are cut and leave the frame each on their own
    return any(
        has_pixels
        and actor is not None
        and actor.GetVisibility()
        and _in_frame(viewer.renderer, actor)
        for actor, has_pixels in (
            (viewer_object.actor, flat_has_pixels),
            (viewer_object.drape_actor, basemap.has_pixels),
        )
    )


def _in_frame(renderer: vtkRenderer, actor: vtkActor) -> bool:
    """Whether the bounds of an actor with cells meet the camera frustum: true in doubt."""
    # Updates the input of the mapper too
    bounds = actor.GetBounds()
    if actor.GetMapper().GetInput().GetNumberOfCells() == 0:
        return False
    # The vertical exaggeration is in this matrix too
    matrix = renderer.GetActiveCamera().GetCompositeProjectionTransformMatrix(
        renderer.GetTiledAspectRatio(), -1, 1
    )
    to_clip = np.array(matrix.GetData()).reshape(4, 4)
    corners = np.array([(*corner, 1.0) for corner in product(bounds[:2], bounds[2:4], bounds[4:])])
    clip = corners @ to_clip.T
    axes, w = clip[:, :3], clip[:, 3:]
    # Out of the frame when every corner is on the outer side of one plane
    return not ((axes < -w).all(axis=0).any() or (axes > w).all(axis=0).any())


def _text_property(font_size: int) -> vtkTextProperty:
    text_property = vtkTextProperty()
    text_property.SetFontFamilyToArial()
    text_property.SetFontSize(font_size)
    text_property.SetColor(0.0, 0.0, 0.0)
    text_property.SetBackgroundColor(1.0, 1.0, 1.0)
    text_property.SetBackgroundOpacity(BACKING_OPACITY)
    return text_property


def _text_size(text: str, text_property: vtkTextProperty, dpi: int) -> tuple[int, int]:
    box = [0, 0, 0, 0]
    vtkTextRenderer.GetInstance().GetBoundingBox(text_property, text, box, dpi)
    return box[1] - box[0] + 1, box[3] - box[2] + 1


def _padding(font_size: int, dpi: int) -> int:
    """The pixels kept free on each side of the text."""
    return max(MIN_PADDING, ceil(PADDING_RATIO * font_size * dpi / POINTS_PER_INCH))


def _wrap(text: str, text_property: vtkTextProperty, max_width: float, dpi: int) -> str:
    def fits(line: str) -> bool:
        return _text_size(line, text_property, dpi)[0] <= max_width

    lines: list[str] = []
    line = ""
    for word in text.split():
        candidate = f"{line} {word}" if line else word
        if fits(candidate):
            line = candidate
            continue
        if line:
            lines.append(line)
        line = ""
        # Broken only when it is wider than a line
        for character in word:
            if line and not fits(line + character):
                lines.append(line)
                line = ""
            line += character
    return "\n".join([*lines, line])


def layout_attribution(text: str, size: tuple[int, int], dpi: int) -> tuple[str, int, int]:
    """The text wrapped for an image, its font size, smaller when the block is too tall, and the
    height of the block in pixels, padding included."""
    width, height = size
    pixels = max(MIN_FONT_PIXELS, round(FONT_RATIO * min(size)))
    while True:
        font_size = max(1, round(pixels * POINTS_PER_INCH / dpi))
        text_property = _text_property(font_size)
        margins = 2 * _padding(font_size, dpi)
        wrapped = _wrap(text, text_property, WIDTH_RATIO * width - margins, dpi)
        block_height = _text_size(wrapped, text_property, dpi)[1] + margins
        if pixels <= MIN_LEGIBLE_PIXELS or block_height <= height:
            return wrapped, font_size, block_height
        pixels -= 1


@contextmanager
def drawn_attribution(viewer: Viewer, text: str) -> Iterator[int]:
    """The text at the bottom left of the viewer, for the renders of the context only.
    Gives the height it takes, in pixels."""
    if not text:
        yield 0
        return
    render_window = viewer.render_window
    dpi = render_window.GetDPI()
    wrapped, font_size, block_height = layout_attribution(text, render_window.GetSize(), dpi)
    padding = _padding(font_size, dpi)
    actor = vtkTextActor()
    actor.SetInput(wrapped)
    actor.SetTextProperty(_text_property(font_size))
    actor.SetPosition(padding, padding)
    viewer.renderer.AddViewProp(actor)
    try:
        yield block_height
    finally:
        viewer.renderer.RemoveViewProp(actor)
