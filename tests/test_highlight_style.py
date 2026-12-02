# Standard library imports

# Third party imports
import pytest
from vtkmodules.vtkFiltersSources import vtkCubeSource
from vtkmodules.vtkIOXML import vtkXMLMultiBlockDataReader
from vtkmodules.vtkRenderingCore import vtkActor, vtkCompositePolyDataMapper, vtkDataSetMapper

# Local application imports
from opengeodeweb_viewer.object.object_methods import (
    apply_highlight_style,
    highlight_whole_components,
)
from opengeodeweb_viewer.vtk_pipeline import VtkPipeline
from opengeodeweb_viewer.vtk_protocol import VtkView

RGB_MAX = 255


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
