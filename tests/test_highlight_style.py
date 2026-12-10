# Standard library imports

# Third party imports
import pytest
from vtkmodules.vtkFiltersSources import vtkCubeSource, vtkLineSource, vtkPointSource
from vtkmodules.vtkIOXML import vtkXMLMultiBlockDataReader
from vtkmodules.vtkRenderingCore import vtkActor, vtkCompositePolyDataMapper, vtkDataSetMapper

# Local application imports
from opengeodeweb_viewer.colors import RGB_MAX
from opengeodeweb_viewer.highlight import (
    DEFAULT_HIGHLIGHT_COLORS,
    HighlightColors,
    apply_highlight_colors,
    apply_highlight_style,
    highlight_whole_components,
    highlight_whole_model,
    is_whole_model,
)
from opengeodeweb_viewer.vtk_pipeline import VtkPipeline
from opengeodeweb_viewer.vtk_protocol import VtkView
from tests.helpers.colors import rgb

ORANGE = rgb(244, 136, 48)
AUBURN = rgb(71, 37, 10)
ANTHRACITE = rgb(30, 30, 30)
ORANGE = rgb(0xF4, 0x88, 0x30)
AUBURN = rgb(0x47, 0x25, 0x0A)
ANTHRACITE = rgb(0x1E, 0x1E, 0x1E)
BRAND_COLORS = HighlightColors(
    color=ORANGE,
    outline_color=AUBURN,
    surfaces_color=ORANGE,
    lines_color=ANTHRACITE,
    corners_color=AUBURN,
)


def test_highlight_has_neutral_colors_by_default() -> None:
    actor = vtkActor()

    apply_highlight_style(actor, vtkDataSetMapper(), DEFAULT_HIGHLIGHT_COLORS)

    assert actor.GetProperty().GetColor() == pytest.approx(ORANGE)
    assert actor.GetProperty().GetEdgeColor() == pytest.approx(AUBURN)


def test_highlight_takes_the_colors_set_by_the_app() -> None:
    actor = vtkActor()

    apply_highlight_style(actor, vtkDataSetMapper(), BRAND_COLORS)

    assert actor.GetProperty().GetColor() == pytest.approx(ORANGE)
    assert actor.GetProperty().GetEdgeColor() == pytest.approx(AUBURN)


def test_an_existing_highlight_takes_the_new_colors() -> None:
    actor = vtkActor()
    apply_highlight_style(actor, vtkDataSetMapper(), DEFAULT_HIGHLIGHT_COLORS)

    apply_highlight_colors(actor, BRAND_COLORS)

    assert actor.GetProperty().GetColor() == pytest.approx(ORANGE)
    assert actor.GetProperty().GetEdgeColor() == pytest.approx(AUBURN)


def test_whole_components_are_highlighted_without_edges() -> None:
    pipeline = VtkPipeline(vtkXMLMultiBlockDataReader(), vtkCompositePolyDataMapper())
    apply_highlight_style(
        pipeline.highlight.actor, pipeline.highlight.mapper, DEFAULT_HIGHLIGHT_COLORS
    )
    cube = vtkCubeSource()
    cube.Update()

    highlight_whole_components(pipeline.highlight, [cube.GetOutput()])

    assert not pipeline.highlight.actor.GetProperty().GetEdgeVisibility()
    assert pipeline.highlight.mapper.GetInputDataObject(0, 0).GetNumberOfCells() == 6


def test_a_picked_cell_is_outlined_after_a_component_highlight() -> None:
    pipeline = VtkPipeline(vtkXMLMultiBlockDataReader(), vtkCompositePolyDataMapper())
    apply_highlight_style(
        pipeline.highlight.actor, pipeline.highlight.mapper, DEFAULT_HIGHLIGHT_COLORS
    )
    cube = vtkCubeSource()
    cube.Update()
    highlight_whole_components(pipeline.highlight, [cube.GetOutput()])

    VtkView().update_highlight(pipeline, 0, "CELL", cube.GetOutput())

    assert pipeline.highlight.actor.GetProperty().GetEdgeVisibility()


def test_a_highlight_of_every_component_is_the_whole_model() -> None:
    types = {1: "corners", 2: "lines", 3: "surfaces"}

    assert is_whole_model([1, 2, 3], types)
    assert not is_whole_model([2, 3], types)
    assert not is_whole_model([], types)


def test_the_whole_model_is_highlighted_with_a_color_per_component_type() -> None:
    pipeline = VtkPipeline(vtkXMLMultiBlockDataReader(), vtkCompositePolyDataMapper())
    apply_highlight_style(
        pipeline.highlight.actor, pipeline.highlight.mapper, DEFAULT_HIGHLIGHT_COLORS
    )
    sources = [vtkCubeSource(), vtkLineSource(), vtkPointSource()]
    for source in sources:
        source.Update()
    surface, line, corner = (source.GetOutput() for source in sources)

    highlight_whole_model(
        pipeline.highlight,
        [(surface, "surfaces"), (line, "lines"), (corner, "corners")],
        BRAND_COLORS,
    )

    mapper = pipeline.highlight.mapper
    assert mapper.GetScalarVisibility()
    assert not pipeline.highlight.actor.GetProperty().GetEdgeVisibility()
    colors = mapper.GetInputDataObject(0, 0).GetCellData().GetArray(mapper.GetArrayName())
    first_cells = {"surfaces": 0, "lines": 6, "corners": 7}
    assert [
        tuple(component / RGB_MAX for component in colors.GetTuple3(cell))
        for cell in first_cells.values()
    ] == [
        pytest.approx(ORANGE, abs=0.5 / RGB_MAX),
        pytest.approx(ANTHRACITE, abs=0.5 / RGB_MAX),
        pytest.approx(AUBURN, abs=0.5 / RGB_MAX),
    ]


def test_the_whole_model_has_neutral_colors_by_default() -> None:
    pipeline = VtkPipeline(vtkXMLMultiBlockDataReader(), vtkCompositePolyDataMapper())
    apply_highlight_style(
        pipeline.highlight.actor, pipeline.highlight.mapper, DEFAULT_HIGHLIGHT_COLORS
    )
    sources = [vtkCubeSource(), vtkLineSource()]
    for source in sources:
        source.Update()
    surface, line = (source.GetOutput() for source in sources)

    highlight_whole_model(
        pipeline.highlight, [(surface, "surfaces"), (line, "lines")], DEFAULT_HIGHLIGHT_COLORS
    )

    mapper = pipeline.highlight.mapper
    colors = mapper.GetInputDataObject(0, 0).GetCellData().GetArray(mapper.GetArrayName())
    assert [
        tuple(component / RGB_MAX for component in colors.GetTuple3(cell)) for cell in (0, 6)
    ] == [
        pytest.approx(ORANGE, abs=0.5 / RGB_MAX),
        pytest.approx(ANTHRACITE, abs=0.5 / RGB_MAX),
    ]


def test_some_components_take_the_highlight_color_after_the_whole_model() -> None:
    pipeline = VtkPipeline(vtkXMLMultiBlockDataReader(), vtkCompositePolyDataMapper())
    apply_highlight_style(
        pipeline.highlight.actor, pipeline.highlight.mapper, DEFAULT_HIGHLIGHT_COLORS
    )
    cube = vtkCubeSource()
    cube.Update()
    highlight_whole_model(
        pipeline.highlight, [(cube.GetOutput(), "surfaces")], DEFAULT_HIGHLIGHT_COLORS
    )

    highlight_whole_components(pipeline.highlight, [cube.GetOutput()])

    assert not pipeline.highlight.mapper.GetScalarVisibility()
    assert pipeline.highlight.actor.GetProperty().GetColor() == pytest.approx(ORANGE)


def test_a_picked_cell_takes_the_highlight_color_after_the_whole_model() -> None:
    pipeline = VtkPipeline(vtkXMLMultiBlockDataReader(), vtkCompositePolyDataMapper())
    apply_highlight_style(
        pipeline.highlight.actor, pipeline.highlight.mapper, DEFAULT_HIGHLIGHT_COLORS
    )
    cube = vtkCubeSource()
    cube.Update()
    highlight_whole_model(
        pipeline.highlight, [(cube.GetOutput(), "surfaces")], DEFAULT_HIGHLIGHT_COLORS
    )

    VtkView().update_highlight(pipeline, 0, "CELL", cube.GetOutput())

    assert not pipeline.highlight.mapper.GetScalarVisibility()
