# Standard library imports
from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import vtkmodules.vtkRenderingOpenGL2  # noqa: F401 registers the OpenGL render window backend

# Third party imports
from vtkmodules.vtkInteractionStyle import vtkInteractorStyleTrackball
from vtkmodules.vtkInteractionWidgets import vtkOrientationMarkerWidget
from vtkmodules.vtkRenderingAnnotation import vtkAxesActor, vtkCubeAxesActor
from vtkmodules.vtkRenderingCore import vtkActor, vtkRenderer, vtkRenderWindow
from vtkmodules.vtkRenderingUI import vtkGenericRenderWindowInteractor

# Local application imports
from opengeodeweb_viewer.orientation_marker import style_marker
from opengeodeweb_viewer.text_style import TextStyle, style_grid_scale
from opengeodeweb_viewer.vtk_pipeline import ClippingPlanePreview, RulerPipeline

if TYPE_CHECKING:
    from vtkmodules.vtkWebCore import vtkObjectIdMap

    from opengeodeweb_viewer.viewer.viewer_object import ViewerObject

DEFAULT_BACKGROUND = (180 / 255, 180 / 255, 180 / 255)

# The render window class picked by vtkRenderWindow's backend detection
_render_window_class: list[type[vtkRenderWindow]] = []


def detect_render_window_class() -> type[vtkRenderWindow]:
    """The backend is detected once: on Windows, the detection tries a GPU window, which resets
    the OpenGL functions the windows already created use, before it falls back on OSMesa. It
    takes seconds there, so the server detects it as it starts, not within a request.
    """
    if not _render_window_class:
        _render_window_class.append(type(vtkRenderWindow()))
    return _render_window_class[0]


@dataclass
class Viewer:
    """Everything one view shows: its own render window, viewer widgets and data render side."""

    viewer_id: str
    view_id: str
    renderer: vtkRenderer
    render_window: vtkRenderWindow
    # The vtkWeb map the render window is registered in, under view_id
    object_id_map: vtkObjectIdMap
    grid_scale: vtkCubeAxesActor = field(init=False)
    axes: vtkAxesActor = field(init=False)
    interactor: vtkGenericRenderWindowInteractor = field(init=False)
    widget: vtkOrientationMarkerWidget = field(init=False)
    ruler: RulerPipeline = field(init=False)
    text_style: TextStyle = field(init=False)
    basemaps_dirty: bool = False
    preview_actor: vtkActor | None = None
    clipping_plane_previews: list[ClippingPlanePreview] = field(default_factory=list)
    objects: dict[str, ViewerObject] = field(default_factory=dict)

    def __post_init__(self) -> None:
        # The interactor and the axes widget own a renderer in the render window: they are built
        # once, a reset building them again would leave the previous ones in it
        render_window_interactor = vtkGenericRenderWindowInteractor()
        render_window_interactor.SetRenderWindow(self.render_window)
        render_window_interactor.SetInteractorStyle(vtkInteractorStyleTrackball())
        render_window_interactor.EnableRenderOff()
        self.interactor = render_window_interactor
        widget = vtkOrientationMarkerWidget()
        widget.SetInteractor(render_window_interactor)
        widget.SetViewport(0.8, 0.0, 1, 0.2)
        self.axes = vtkAxesActor()
        widget.SetOrientationMarker(self.axes)
        widget.EnabledOn()
        widget.InteractiveOff()
        self.widget = widget
        self.reset()

    @classmethod
    def create(cls, viewer_id: str, object_id_map: vtkObjectIdMap) -> Viewer:
        renderer = vtkRenderer()
        render_window = detect_render_window_class()()
        render_window.AddRenderer(renderer)
        render_window.SetOffScreenRendering(True)  # noqa: FBT003 VTK API
        view_id = str(object_id_map.GetGlobalId(render_window))
        return cls(viewer_id, view_id, renderer, render_window, object_id_map)

    def dispose(self) -> None:
        self.widget.EnabledOff()
        # OpenGL names belong to one context: the props of this viewer release theirs in
        # its own context, before their mappers go while another viewer's context is current
        self.render_window.MakeCurrent()
        self.render_window.ReleaseGraphicsResources(self.render_window)
        self.renderer.RemoveAllViewProps()
        self.objects.clear()
        self.clipping_plane_previews = []
        self.preview_actor = None
        self.render_window.Finalize()
        self.object_id_map.FreeObject(self.render_window)

    def reset(self) -> None:
        renderer = self.renderer
        renderer.RemoveAllViewProps()
        # The props of the objects went with them
        self.objects.clear()
        self.preview_actor = None
        self.clipping_plane_previews = []

        grid_scale = vtkCubeAxesActor()
        grid_scale.SetCamera(renderer.GetActiveCamera())
        grid_scale.DrawXGridlinesOn()
        grid_scale.DrawYGridlinesOn()
        grid_scale.DrawZGridlinesOn()
        grid_scale.SetGridLineLocation(grid_scale.VTK_GRID_LINES_FURTHEST)
        grid_scale.SetFlyModeToOuterEdges()
        grid_scale.SetXTitle("X")
        grid_scale.SetYTitle("Y")
        grid_scale.SetZTitle("Z")
        grid_scale.VisibilityOff()
        self.grid_scale = grid_scale
        renderer.AddActor(grid_scale)

        ruler = RulerPipeline()
        ruler.add_to_renderer(renderer)
        self.ruler = ruler

        self.text_style = TextStyle()
        self.apply_text_style()

        renderer.SetBackground(DEFAULT_BACKGROUND)
        renderer.ResetCamera()

    def apply_text_style(self) -> None:
        """Style the viewer widgets: the scalar bars layout is the caller's, it needs the data."""
        style = self.text_style
        style_grid_scale(self.grid_scale, style)
        style_marker(self.widget.GetOrientationMarker(), style)
        self.ruler.set_text_color(None if style.is_default else style.rgb, style.opacity)
