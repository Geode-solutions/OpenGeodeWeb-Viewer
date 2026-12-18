"""Highlight of the picked cells and points, and of the components of a model."""

# Standard library imports
from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

# Third party imports
import geode_style
from vtkmodules.vtkCommonCore import vtkUnsignedCharArray
from vtkmodules.vtkFiltersCore import vtkAppendDataSets

# Local application imports
from opengeodeweb_viewer.colors import RGB_MAX, Rgb

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping

    from vtkmodules.vtkCommonDataModel import vtkDataSet
    from vtkmodules.vtkRenderingCore import vtkActor, vtkDataSetMapper

    from opengeodeweb_viewer.vtk_pipeline import HighlightPipeline


@dataclass(frozen=True)
class HighlightColors:
    """The highlight colors of a viewer, VTK RGB (0-1)."""

    # Some components, a picked cell or point
    color: Rgb
    # The outline of a picked cell
    outline_color: Rgb
    # A whole model highlighted shows each component type in its own color; blocks take surfaces'
    surfaces_color: Rgb
    lines_color: Rgb
    corners_color: Rgb


# Geode-solutions style colors, so the viewer carries the branding by default. Named fields: a
# highlight color added to a later Style release does not break the import
_STYLE_HIGHLIGHT_COLORS = geode_style.VIEWER_HIGHLIGHT_COLORS
DEFAULT_HIGHLIGHT_COLORS = HighlightColors(
    color=_STYLE_HIGHLIGHT_COLORS["color"],
    outline_color=_STYLE_HIGHLIGHT_COLORS["outline_color"],
    surfaces_color=_STYLE_HIGHLIGHT_COLORS["surfaces_color"],
    lines_color=_STYLE_HIGHLIGHT_COLORS["lines_color"],
    corners_color=_STYLE_HIGHLIGHT_COLORS["corners_color"],
)

HIGHLIGHT_COLOR_ARRAY = "highlight_color"
# Pulls the highlight in front of the object it covers (negative = towards the camera).
# In depth steps and slope units, so it holds whatever the model scale or the camera.
HIGHLIGHT_POLYGON_OFFSET = -2.0


def apply_highlight_colors(actor: vtkActor, colors: HighlightColors) -> None:
    prop = actor.GetProperty()
    prop.SetColor(*colors.color)
    prop.SetEdgeColor(*colors.outline_color)


def apply_highlight_style(
    actor: vtkActor, mapper: vtkDataSetMapper, colors: HighlightColors
) -> None:
    mapper.ScalarVisibilityOff()
    mapper.SetResolveCoincidentTopologyToPolygonOffset()
    mapper.SetRelativeCoincidentTopologyPolygonOffsetParameters(
        HIGHLIGHT_POLYGON_OFFSET, HIGHLIGHT_POLYGON_OFFSET
    )
    prop = actor.GetProperty()
    prop.SetLineWidth(4)
    prop.SetPointSize(15)
    prop.LightingOff()
    prop.EdgeVisibilityOn()
    apply_highlight_colors(actor, colors)
    actor.SetMapper(mapper)
    actor.VisibilityOff()
    actor.UseBoundsOff()


def is_whole_model(block_ids: Iterable[int], component_types: Mapping[int, str]) -> bool:
    """Whether the highlighted blocks are every component of the model."""
    return bool(component_types) and component_types.keys() <= set(block_ids)


def _show_whole_components(highlight: HighlightPipeline, append: vtkAppendDataSets) -> None:
    """Outlining each cell of whole components would hide their color."""
    append.Update()
    highlight.mapper.SetInputDataObject(append.GetOutput())
    highlight.actor.GetProperty().EdgeVisibilityOff()


def highlight_whole_components(highlight: HighlightPipeline, blocks: Iterable[vtkDataSet]) -> None:
    """Show some components of a model in the highlight color."""
    append = vtkAppendDataSets()
    for block in blocks:
        append.AddInputData(block)
    highlight.mapper.ScalarVisibilityOff()
    _show_whole_components(highlight, append)


def _component_type_color(colors: HighlightColors, component_type: str) -> Rgb:
    return {
        "surfaces": colors.surfaces_color,
        "lines": colors.lines_color,
        "corners": colors.corners_color,
    }.get(component_type, colors.surfaces_color)


def _with_cell_color(block: vtkDataSet, color: Rgb) -> vtkDataSet:
    """A shallow copy of block whose cells all have color, the block itself left untouched."""
    colored = block.NewInstance()
    colored.ShallowCopy(block)
    cell_colors = vtkUnsignedCharArray()
    cell_colors.SetName(HIGHLIGHT_COLOR_ARRAY)
    cell_colors.SetNumberOfComponents(3)
    cell_colors.SetNumberOfTuples(colored.GetNumberOfCells())
    for component, value in enumerate(color):
        cell_colors.FillComponent(component, round(value * RGB_MAX))
    colored.GetCellData().AddArray(cell_colors)
    return colored


def highlight_whole_model(
    highlight: HighlightPipeline,
    typed_blocks: Iterable[tuple[vtkDataSet, str]],
    colors: HighlightColors,
) -> None:
    """Show every component of a model, each in the color of its component type."""
    append = vtkAppendDataSets()
    for block, component_type in typed_blocks:
        append.AddInputData(_with_cell_color(block, _component_type_color(colors, component_type)))
    mapper = highlight.mapper
    mapper.ScalarVisibilityOn()
    mapper.SetScalarModeToUseCellFieldData()
    mapper.SelectColorArray(HIGHLIGHT_COLOR_ARRAY)
    mapper.SetColorModeToDirectScalars()
    _show_whole_components(highlight, append)
