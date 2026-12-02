# Standard library imports

# Third party imports
import pytest
from vtkmodules.vtkRenderingCore import vtkActor, vtkDataSetMapper

# Local application imports
from opengeodeweb_viewer.object.object_methods import apply_highlight_style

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
