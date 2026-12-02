# Standard library imports

# Third party imports
import pytest
from vtkmodules.vtkFiltersSources import vtkCubeSource, vtkLineSource, vtkPointSource
from vtkmodules.vtkIOXML import vtkXMLMultiBlockDataReader
from vtkmodules.vtkRenderingCore import vtkActor, vtkCompositePolyDataMapper, vtkDataSetMapper

# Local application imports
from opengeodeweb_viewer.object.object_methods import (
    apply_highlight_style,
    highlight_whole_components,
    highlight_whole_model,
    is_whole_model,
)
from opengeodeweb_viewer.vtk_pipeline import VtkPipeline
from opengeodeweb_viewer.vtk_protocol import VtkView
from tests.helpers.colors import RGB_MAX, rgb


def test_highlight_has_the_color_of_the_import_button() -> None:
    actor = vtkActor()

    apply_highlight_style(actor, vtkDataSetMapper())

    # Geode Solutions brand Orange (#F48830), the accent color of the app's Import button
    assert actor.GetProperty().GetColor() == pytest.approx(
        (244 / RGB_MAX, 136 / RGB_MAX, 48 / RGB_MAX)
    )
    # Brand Auburn (#47250A), the dark orange of the brand palette, outlines it
    assert actor.GetProperty().GetEdgeColor() == pytest.approx(
        (71 / RGB_MAX, 37 / RGB_MAX, 10 / RGB_MAX)
    )


def test_whole_components_are_highlighted_without_edges() -> None:
    pipeline = VtkPipeline(vtkXMLMultiBlockDataReader(), vtkCompositePolyDataMapper())
    apply_highlight_style(pipeline.highlight.actor, pipeline.highlight.mapper)
    cube = vtkCubeSource()
    cube.Update()

    highlight_whole_components(pipeline.highlight, [cube.GetOutput()])

    assert not pipeline.highlight.actor.GetProperty().GetEdgeVisibility()
    assert pipeline.highlight.mapper.GetInputDataObject(0, 0).GetNumberOfCells() == 6


def test_a_picked_cell_is_outlined_after_a_component_highlight() -> None:
    pipeline = VtkPipeline(vtkXMLMultiBlockDataReader(), vtkCompositePolyDataMapper())
    apply_highlight_style(pipeline.highlight.actor, pipeline.highlight.mapper)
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
    apply_highlight_style(pipeline.highlight.actor, pipeline.highlight.mapper)
    sources = [vtkCubeSource(), vtkLineSource(), vtkPointSource()]
    for source in sources:
        source.Update()
    surface, line, corner = (source.GetOutput() for source in sources)

    highlight_whole_model(
        pipeline.highlight, [(surface, "surfaces"), (line, "lines"), (corner, "corners")]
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
        pytest.approx(rgb(0xF4, 0x88, 0x30)),
        pytest.approx(rgb(0x47, 0x25, 0x0A)),
        pytest.approx(rgb(0x1E, 0x1E, 0x1E)),
    ]


def test_some_components_are_highlighted_in_orange_after_the_whole_model() -> None:
    pipeline = VtkPipeline(vtkXMLMultiBlockDataReader(), vtkCompositePolyDataMapper())
    apply_highlight_style(pipeline.highlight.actor, pipeline.highlight.mapper)
    cube = vtkCubeSource()
    cube.Update()
    highlight_whole_model(pipeline.highlight, [(cube.GetOutput(), "surfaces")])

    highlight_whole_components(pipeline.highlight, [cube.GetOutput()])

    assert not pipeline.highlight.mapper.GetScalarVisibility()
    assert pipeline.highlight.actor.GetProperty().GetColor() == pytest.approx(rgb(0xF4, 0x88, 0x30))


def test_a_picked_cell_is_orange_after_the_whole_model() -> None:
    pipeline = VtkPipeline(vtkXMLMultiBlockDataReader(), vtkCompositePolyDataMapper())
    apply_highlight_style(pipeline.highlight.actor, pipeline.highlight.mapper)
    cube = vtkCubeSource()
    cube.Update()
    highlight_whole_model(pipeline.highlight, [(cube.GetOutput(), "surfaces")])

    VtkView().update_highlight(pipeline, 0, "CELL", cube.GetOutput())

    assert not pipeline.highlight.mapper.GetScalarVisibility()
