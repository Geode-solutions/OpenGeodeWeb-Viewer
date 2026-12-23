from __future__ import annotations

# Standard library imports
from typing import TYPE_CHECKING, cast

# Third party imports
import numpy as np
import pytest
from vtkmodules.util.numpy_support import vtk_to_numpy
from vtkmodules.vtkCommonTransforms import vtkTransform
from vtkmodules.vtkIOImage import vtkJPEGReader, vtkPNGReader
from vtkmodules.vtkRenderingCore import (
    vtkColorTransferFunction,
    vtkTextActor,
    vtkTextProperty,
    vtkTextRenderer,
)
from vtkmodules.vtkWebCore import vtkWebApplication

# Local application imports
from opengeodeweb_viewer.basemap_attribution import (
    drawn_attribution,
    layout_attribution,
    shown_attribution,
)
from opengeodeweb_viewer.basemap_compose import basemap_texture
from opengeodeweb_viewer.basemap_drape import drape_actor
from opengeodeweb_viewer.basemap_pipeline import compose
from opengeodeweb_viewer.rpc.mesh.schemas import MapState
from opengeodeweb_viewer.rpc.viewer.schemas.clipping_planes import Plane
from opengeodeweb_viewer.rpc.viewer.viewer_protocols import VtkViewerView
from opengeodeweb_viewer.viewer import Viewer
from opengeodeweb_viewer.vtk_pipeline import BasemapState
from tests.basemap_compose_helpers import SHAPE, color_image
from tests.basemap_drape_helpers import basemap_plane
from tests.mesh.mesh_helpers import apply_basemap, send_basemap, show, view_with_basemap

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from vtkmodules.vtkRenderingAnnotation import vtkScalarBarActor
    from vtkmodules.vtkRenderingCore import vtkRenderWindow

    from opengeodeweb_viewer.object.object_methods import VtkObjectView
    from tests.conftest import ServerMonitor

OPAQUE = (10, 20, 30, 255)
TRANSPARENT = (10, 20, 30, 0)
CREDIT = "© OpenStreetMap contributors"
STACKED_CREDIT = " | ".join(
    f"© Géoportail source {index}, données à accès ouvert, Licence Ouverte" for index in range(6)
)
LONG_URL = "https://example.com/" + "terms-of-use/" * 12
# The text scale of VTK: a point is a pixel at this resolution
BASE_DPI = 72
TAKE_SCREENSHOT = (
    VtkViewerView.viewer_prefix + VtkViewerView.viewer_schemas_dict["take_screenshot"]["rpc"]
)


def set_basemap(  # noqa: PLR0913 one keyword per state of the map
    view: VtkObjectView,
    data_id: str,
    attribution: str,
    *,
    detail_of: str | None = None,
    color: tuple[int, int, int, int] | None = OPAQUE,
    visible: bool = True,
    opacity: float = 1.0,
    crop: bool = False,
) -> None:
    """The data as a basemap of one map; without color, a map without tile."""
    basemap = BasemapState(
        maps=[("map", [] if color is None else ["source"])],
        images={} if color is None else {"source": color_image(color)},
        layers={"map": MapState(crop=crop, map="map", opacity=opacity, visible=visible)},
        detail_of=detail_of,
        drape_ids=["data"],
        attribution=attribution,
    )
    compose(basemap, SHAPE)
    view.get_data_base()[data_id].basemap = basemap


def view_with_credit(attribution: str = CREDIT) -> tuple[VtkObjectView, Viewer]:
    """A credited basemap framed by the camera of "viewer_1"."""
    view, viewer = view_with_basemap()
    set_basemap(view, "basemap", attribution)
    for viewer_object in viewer.objects.values():
        viewer_object.actor.SetMapper(viewer_object.mapper)
    viewer.renderer.ResetCamera(viewer.objects["basemap"].actor.GetBounds())
    return view, viewer


def text_actors(viewer: Viewer) -> list[vtkTextActor]:
    props = viewer.renderer.GetViewProps()
    props.InitTraversal()
    shown = [props.GetNextProp() for _ in range(props.GetNumberOfItems())]
    return [prop for prop in shown if isinstance(prop, vtkTextActor)]


def test_the_base_is_credited() -> None:
    view, viewer = view_with_credit()
    assert shown_attribution(view.get_data_base(), viewer) == CREDIT


def test_a_detail_adds_its_own_sources_after_those_of_its_base() -> None:
    view, viewer = view_with_credit("A | B")
    # Before the base in the database: the base still comes first
    set_basemap(view, "other", "B | C", detail_of="basemap")
    assert shown_attribution(view.get_data_base(), viewer) == "A | B | C"


def test_a_basemap_without_attribution_has_no_credit() -> None:
    view, viewer = view_with_credit("")
    assert shown_attribution(view.get_data_base(), viewer) == ""


@pytest.mark.parametrize(
    "state",
    [{"visible": False}, {"opacity": 0.0}, {"color": None}, {"color": TRANSPARENT}],
    ids=["layers hidden", "zero opacity", "no tile", "transparent tiles"],
)
def test_an_empty_map_has_no_credit(state: dict[str, object]) -> None:
    view, viewer = view_with_credit()
    set_basemap(view, "basemap", CREDIT, **state)  # type: ignore[arg-type]
    assert shown_attribution(view.get_data_base(), viewer) == ""


def test_the_credit_follows_the_layers() -> None:
    view, viewer = view_with_credit()
    basemap = view.get_data_base()["basemap"].basemap
    assert basemap is not None
    shown = basemap.layers
    basemap.layers = {"map": MapState(crop=False, map="map", opacity=1.0, visible=False)}
    compose(basemap, SHAPE)
    assert shown_attribution(view.get_data_base(), viewer) == ""
    basemap.layers = shown
    compose(basemap, SHAPE)
    assert shown_attribution(view.get_data_base(), viewer) == CREDIT


def test_a_hidden_basemap_has_no_credit() -> None:
    view, viewer = view_with_credit()
    view.set_visibility("viewer_1", "basemap", visibility=False)
    assert shown_attribution(view.get_data_base(), viewer) == ""


def test_a_basemap_clipped_away_has_no_credit() -> None:
    view, viewer = view_with_credit()
    x_min, x_max, *_ = viewer.objects["basemap"].actor.GetBounds()
    middle, outside = (x_min + x_max) / 2, x_min - 1
    view.set_clipping_planes(viewer, ["data"], [Plane(normal=[1, 0, 0], origin=[middle, 0, 0])])
    assert shown_attribution(view.get_data_base(), viewer) == CREDIT
    view.set_clipping_planes(viewer, ["data"], [Plane(normal=[1, 0, 0], origin=[outside, 0, 0])])
    assert shown_attribution(view.get_data_base(), viewer) == ""


def test_a_drape_keeps_the_credit_of_a_flat_map_clipped_away() -> None:
    view, viewer = view_with_credit()
    # A plane above the flat map, under the relief it drapes
    view.set_clipping_planes(viewer, ["data"], [Plane(normal=[0, 0, -1], origin=[0, 0, 1])])
    assert shown_attribution(view.get_data_base(), viewer) == ""
    drape = drape_actor(basemap_plane(z=2.0), basemap_texture(color_image(OPAQUE)))
    viewer.objects["basemap"].drape_actor = drape
    viewer.renderer.ResetCamera(drape.GetBounds())
    assert shown_attribution(view.get_data_base(), viewer) == CREDIT


def test_a_flat_map_hidden_by_its_crop_has_no_credit() -> None:
    view, viewer = view_with_credit()
    set_basemap(view, "basemap", CREDIT, crop=True)
    view.mark_basemaps_dirty()
    view.refresh_basemaps(viewer)
    basemap = viewer.objects["basemap"]
    assert not basemap.actor.GetVisibility()
    assert basemap.drape_actor is not None
    assert shown_attribution(view.get_data_base(), viewer) == CREDIT
    # The relief leaves the frame: the flat map, still in it, is not drawn
    x_min, x_max, *_ = basemap.actor.GetBounds()
    basemap.drape_actor.SetPosition(10 * (x_max - x_min), 0.0, 0.0)
    assert shown_attribution(view.get_data_base(), viewer) == ""


@pytest.mark.parametrize("detail", [False, True], ids=["base", "detail"])
@pytest.mark.parametrize(
    ("sources", "opacity"), [(["source"], 0.0), ([], 1.0)], ids=["zero opacity", "no tile"]
)
def test_an_empty_map_around_a_cropped_one_has_no_credit(
    sources: list[str], opacity: float, *, detail: bool
) -> None:
    view, viewer = view_with_credit()
    data_id, credit, others = ("other", "C", CREDIT) if detail else ("basemap", CREDIT, "")
    set_basemap(view, data_id, credit, crop=True, detail_of="basemap" if detail else None)
    basemap = view.get_data_base()[data_id].basemap
    assert basemap is not None
    basemap.maps.append(("around", sources))
    around = MapState(crop=False, map="around", opacity=opacity, visible=True)
    basemap.layers = {**basemap.layers, "around": around}
    compose(basemap, SHAPE)
    view.mark_basemaps_dirty()
    view.refresh_basemaps(viewer)
    viewer_object = viewer.objects[data_id]
    assert viewer_object.actor.GetVisibility()
    assert viewer_object.drape_actor is not None
    assert credit in shown_attribution(view.get_data_base(), viewer)
    # The relief leaves the frame: the flat map, still in it, shows the empty map only
    x_min, x_max, *_ = viewer_object.actor.GetBounds()
    viewer_object.drape_actor.SetPosition(10 * (x_max - x_min), 0.0, 0.0)
    assert shown_attribution(view.get_data_base(), viewer) == others


def test_a_detail_is_credited_only_with_its_base() -> None:
    view, viewer = view_with_credit()
    set_basemap(view, "other", "C", detail_of="basemap")
    base = viewer.objects.pop("basemap")
    view.mark_basemaps_dirty()
    view.refresh_basemaps(viewer)
    assert shown_attribution(view.get_data_base(), viewer) == ""
    viewer.objects["basemap"] = base
    view.mark_basemaps_dirty()
    view.refresh_basemaps(viewer)
    assert shown_attribution(view.get_data_base(), viewer) == f"{CREDIT} | C"


def test_a_basemap_behind_the_camera_has_no_credit() -> None:
    view, viewer = view_with_credit()
    camera = viewer.renderer.GetActiveCamera()
    position, focal_point = camera.GetPosition(), camera.GetFocalPoint()
    camera.SetFocalPoint(*(2 * eye - at for eye, at in zip(position, focal_point, strict=True)))
    assert shown_attribution(view.get_data_base(), viewer) == ""


def test_the_frame_is_the_one_of_the_window_size() -> None:
    view, viewer = view_with_credit()
    x_min, x_max, *_ = viewer.objects["basemap"].actor.GetBounds()
    camera = viewer.renderer.GetActiveCamera()
    for move, point in (
        (camera.SetPosition, camera.GetPosition()),
        (camera.SetFocalPoint, camera.GetFocalPoint()),
    ):
        move(point[0] + 3 * (x_max - x_min), point[1], point[2])
    viewer.render_window.SetSize(100, 100)
    assert shown_attribution(view.get_data_base(), viewer) == ""
    viewer.render_window.SetSize(1000, 100)
    assert shown_attribution(view.get_data_base(), viewer) == CREDIT


def test_the_frame_follows_the_vertical_exaggeration() -> None:
    view, viewer = view_with_credit()
    actor = viewer.objects["basemap"].actor
    x_min, x_max, *_ = actor.GetBounds()
    height = 10 * (x_max - x_min)
    actor.SetPosition(0.0, 0.0, height)
    camera = viewer.renderer.GetActiveCamera()
    transform = vtkTransform()
    transform.Scale(1, 1, 10)
    camera.SetModelTransformMatrix(transform.GetMatrix())
    x, y, distance = camera.GetPosition()
    for shown_height, credit in ((height, ""), (10 * height, CREDIT)):
        camera.SetFocalPoint(x, y, shown_height)
        camera.SetPosition(x, y, shown_height + distance)
        assert shown_attribution(view.get_data_base(), viewer) == credit


@pytest.mark.parametrize("state", [{"color": None}, {}], ids=["empty", "hidden"])
def test_a_detail_not_shown_leaves_the_credit_of_its_base(state: dict[str, object]) -> None:
    view, viewer = view_with_credit()
    set_basemap(view, "other", "C", detail_of="basemap", **state)  # type: ignore[arg-type]
    if not state:
        view.set_visibility("viewer_1", "other", visibility=False)
    assert shown_attribution(view.get_data_base(), viewer) == CREDIT


def test_a_detail_of_another_viewer_is_not_credited() -> None:
    view, viewer = view_with_credit()
    other_viewer = Viewer.create("viewer_2", vtkWebApplication().GetObjectIdMap())
    view.get_viewers()["viewer_2"] = other_viewer
    show(view, other_viewer, "other")
    set_basemap(view, "other", "C", detail_of="basemap")
    del viewer.objects["other"]
    assert shown_attribution(view.get_data_base(), viewer) == CREDIT


def text_box(text: str, font_size: int, dpi: int) -> list[int]:
    text_property = vtkTextProperty()
    text_property.SetFontFamilyToArial()
    text_property.SetFontSize(font_size)
    box = [0, 0, 0, 0]
    assert vtkTextRenderer.GetInstance().GetBoundingBox(text_property, text, box, dpi)
    return box


def block_size(text: str, font_size: int, dpi: int) -> tuple[int, int]:
    box = text_box(text, font_size, dpi)
    return box[1] - box[0] + 1, box[3] - box[2] + 1


@pytest.mark.parametrize("dpi", [BASE_DPI, 2 * BASE_DPI])
@pytest.mark.parametrize("size", [(200, 150), (800, 600), (8192, 6144)])
@pytest.mark.parametrize("text", [STACKED_CREDIT, LONG_URL], ids=["stacked", "url"])
def test_the_whole_credit_fits_the_image(text: str, size: tuple[int, int], dpi: int) -> None:
    wrapped, font_size, _ = layout_attribution(text, size, dpi)
    assert "".join(wrapped.split()) == "".join(text.split())
    width, height = block_size(wrapped, font_size, dpi)
    assert width <= 0.75 * size[0]
    assert height <= size[1]


def test_words_are_broken_only_when_wider_than_a_line() -> None:
    wrapped, _, _ = layout_attribution(STACKED_CREDIT, (400, 300), BASE_DPI)
    assert "\n" in wrapped
    assert wrapped.split() == STACKED_CREDIT.split()


def test_the_font_grows_with_the_image() -> None:
    sizes = [(200, 150), (1600, 1200), (8192, 6144)]
    assert [layout_attribution(CREDIT, size, BASE_DPI)[1] for size in sizes] == [10, 18, 92]
    # As many pixels on a window of twice the resolution
    assert layout_attribution(CREDIT, (1600, 1200), 2 * BASE_DPI)[1] == 9


def test_a_credit_too_tall_shrinks_to_the_smallest_legible_font() -> None:
    assert 6 <= layout_attribution(STACKED_CREDIT, (200, 100), BASE_DPI)[1] < 10
    assert layout_attribution(STACKED_CREDIT, (1, 1), BASE_DPI)[1] == 6


def test_the_credit_is_drawn_for_the_capture_only() -> None:
    _, viewer = view_with_credit()
    viewer.render_window.SetSize(800, 600)
    with drawn_attribution(viewer, CREDIT):
        assert [actor.GetInput() for actor in text_actors(viewer)] == [CREDIT]
    assert text_actors(viewer) == []


@pytest.mark.parametrize("size", [(200, 150), (800, 600), (8192, 6144)])
@pytest.mark.parametrize("text", ["jgpq", "j" + STACKED_CREDIT], ids=["short", "stacked"])
def test_no_pixel_of_the_credit_is_out_of_the_image(text: str, size: tuple[int, int]) -> None:
    _, viewer = view_with_credit()
    viewer.render_window.SetSize(*size)
    with drawn_attribution(viewer, text):
        (actor,) = text_actors(viewer)
        font_size = actor.GetTextProperty().GetFontSize()
        box = text_box(actor.GetInput(), font_size, viewer.render_window.GetDPI())
        x, y = actor.GetPosition()
        # VTK extends the backing 2 pixels past the text
        assert x + box[0] >= 0
        assert y + box[2] >= 0
        assert x + box[1] + 2 <= 0.75 * size[0]
        assert y + box[3] + 2 < size[1]


def test_a_failed_capture_leaves_no_credit() -> None:
    _, viewer = view_with_credit()

    def fail() -> None:
        msg = "capture"
        raise RuntimeError(msg)

    with pytest.raises(RuntimeError, match="capture"), drawn_attribution(viewer, CREDIT):
        fail()
    assert text_actors(viewer) == []


def test_nothing_is_drawn_without_credit() -> None:
    _, viewer = view_with_credit()
    with drawn_attribution(viewer, ""):
        assert text_actors(viewer) == []


def add_legend(view: VtkObjectView, viewer: Viewer) -> vtkScalarBarActor:
    """A visible scalar bar, where the viewer lays it out."""
    scalar_bar = viewer.objects["data"].scalar_bar
    scalar_bar.SetLookupTable(vtkColorTransferFunction())
    view.update_scalar_bars_layout(viewer)
    return scalar_bar


def legend_rows(scalar_bar: vtkScalarBarActor) -> tuple[float, float]:
    """The bottom and the top of a scalar bar, relative to the height of the image."""
    bottom = scalar_bar.GetPositionCoordinate().GetValue()[1]
    return bottom, bottom + scalar_bar.GetHeight()


def test_the_legend_is_laid_out_above_a_tall_credit() -> None:
    view, viewer = view_with_credit()
    scalar_bar = add_legend(view, viewer)
    normal = legend_rows(scalar_bar)
    viewer.render_window.SetSize(400, 300)
    with drawn_attribution(viewer, STACKED_CREDIT) as block_height:
        (actor,) = text_actors(viewer)
        assert actor.GetInput().count("\n") >= 2
        view.update_scalar_bars_layout(viewer, min_start=block_height / 300)
        bottom, top = legend_rows(scalar_bar)
        _, text_height = block_size(
            actor.GetInput(), actor.GetTextProperty().GetFontSize(), BASE_DPI
        )
        # The padding of the text on both sides
        assert bottom * 300 >= text_height + 2 * actor.GetPosition()[1]
        assert top <= 1
    view.update_scalar_bars_layout(viewer)
    assert legend_rows(scalar_bar) == normal


def test_the_legend_stays_over_a_credit_lower_than_it() -> None:
    view, viewer = view_with_credit()
    scalar_bar = add_legend(view, viewer)
    normal = legend_rows(scalar_bar)
    viewer.render_window.SetSize(1600, 1200)
    with drawn_attribution(viewer, CREDIT) as block_height:
        view.update_scalar_bars_layout(viewer, min_start=block_height / 1200)
        assert legend_rows(scalar_bar) == normal


@pytest.mark.parametrize("size", [(120, 60), (1, 1)])
def test_a_legend_without_room_stays_in_the_image_of_a_whole_credit(size: tuple[int, int]) -> None:
    view, viewer = view_with_credit()
    scalar_bar = add_legend(view, viewer)
    viewer.render_window.SetSize(*size)
    with drawn_attribution(viewer, STACKED_CREDIT) as block_height:
        view.update_scalar_bars_layout(viewer, min_start=block_height / size[1])
        bottom, top = legend_rows(scalar_bar)
        assert 0 <= bottom < top <= 1 + 1e-9
        (actor,) = text_actors(viewer)
        assert "".join(actor.GetInput().split()) == "".join(STACKED_CREDIT.split())


class RecordingWindow:
    """The render window of a viewer that notes the rows of a legend instead of rendering."""

    def __init__(self, render_window: vtkRenderWindow, scalar_bar: vtkScalarBarActor) -> None:
        self.render_window = render_window
        self.scalar_bar = scalar_bar
        self.rendered: list[tuple[float, float]] = []

    def __getattr__(self, name: str) -> object:
        return getattr(self.render_window, name)

    def Render(self) -> None:  # noqa: N802 VTK API
        self.rendered.append(legend_rows(self.scalar_bar))


@pytest.mark.parametrize("size", [{}, {"width": 300, "height": 200}], ids=["same", "resized"])
def test_a_failed_capture_puts_the_legend_back_before_the_live_render(
    size: dict[str, int],
) -> None:
    view, viewer = view_with_credit(STACKED_CREDIT)
    scalar_bar = add_legend(view, viewer)
    normal = legend_rows(scalar_bar)
    viewer.render_window.SetSize(400, 300)
    window = RecordingWindow(viewer.render_window, scalar_bar)
    viewer.render_window = cast("vtkRenderWindow", window)
    viewer_view = VtkViewerView()
    viewer_view.coreServer = view.coreServer
    params = {
        "viewer_id": "viewer_1",
        "filename": "attribution",
        "output_extension": "png",
        "include_background": True,
        **size,
    }
    # The capture cannot read this window
    with pytest.raises(TypeError):
        viewer_view.take_screenshot(params)
    captured, live = window.rendered
    assert captured[0] > normal[0]
    assert live == normal


def call(server: ServerMonitor, name: str, params: dict[str, object]) -> None:
    rpc = f"opengeodeweb_viewer.{name}"
    server.call(rpc, [params])
    server.get_result(rpc)


def screenshot(server: ServerMonitor, folder: Path, **params: object) -> np.ndarray:
    """The pixels of a capture, from its bottom row up."""
    params = {
        "viewer_id": "viewer_1",
        "filename": "attribution",
        "output_extension": "png",
        "include_background": True,
        **params,
    }
    server.call(TAKE_SCREENSHOT, [params])
    path = folder / "capture"
    path.write_bytes(server.get_result(TAKE_SCREENSHOT)["blob"])
    reader = vtkPNGReader() if params["output_extension"] == "png" else vtkJPEGReader()
    reader.SetFileName(str(path))
    reader.Update()
    image = reader.GetOutput()
    width, height, _ = image.GetDimensions()
    scalars = vtk_to_numpy(image.GetPointData().GetScalars())  # type: ignore[no-untyped-call]
    # A copy: the reader frees its image
    return np.array(scalars).reshape(height, width, -1)


def assert_only_bottom_left_differs(
    first: np.ndarray, second: np.ndarray, tolerance: int = 0
) -> None:
    height, width = first.shape[:2]
    difference = np.abs(first.astype(int) - second.astype(int)).max(axis=2)
    rows, columns = np.nonzero(difference > tolerance)
    assert rows.size > 0
    assert rows.max() < height / 4
    assert columns.max() < 0.75 * width


def test_screenshot_draws_the_credit(
    server: ServerMonitor, dataset_factory: Callable[..., str], tmp_path: Path
) -> None:
    basemap_id = apply_basemap(server, dataset_factory)
    big = {"width": 640, "height": 480}
    transparent = {"include_background": False}
    plain = screenshot(server, tmp_path)
    plain_big = screenshot(server, tmp_path, **big)
    plain_transparent = screenshot(server, tmp_path, **transparent)
    plain_jpg = screenshot(server, tmp_path, output_extension="jpg")

    send_basemap(server, basemap_id, attribution=CREDIT)
    assert_only_bottom_left_differs(plain, screenshot(server, tmp_path))
    assert_only_bottom_left_differs(plain_big, screenshot(server, tmp_path, **big))
    # The compression changes a few pixels around the credit
    assert_only_bottom_left_differs(
        plain_jpg, screenshot(server, tmp_path, output_extension="jpg"), tolerance=40
    )

    credited = screenshot(server, tmp_path, **transparent)
    assert_only_bottom_left_differs(plain_transparent, credited)
    rows, columns = np.nonzero((credited != plain_transparent).any(axis=2))
    block = credited[: rows.max() + 1, : columns.max() + 1]
    # The backing, and the text on it
    assert block[..., 3].min() >= 0.7 * 255
    assert (block[..., :3].max(axis=2) < 100).any()

    # A capture that fails, once the credit is drawn
    server.call(
        TAKE_SCREENSHOT,
        [
            {
                "viewer_id": "viewer_1",
                "filename": "attribution",
                "output_extension": "jpg",
                "include_background": False,
            }
        ],
    )
    assert "error" in server.get_rpc_response(TAKE_SCREENSHOT)
    assert server.compare_image("mesh/apply_basemap.jpeg")


def test_screenshot_without_map_has_no_credit(
    server: ServerMonitor, dataset_factory: Callable[..., str], tmp_path: Path
) -> None:
    basemap_id = apply_basemap(server, dataset_factory, attribution=CREDIT)
    for state in (
        {"layers": [{"map": "satellite", "visible": False, "opacity": 1.0, "crop": False}]},
        {"maps": [{"map": "satellite", "sources": []}]},
    ):
        send_basemap(server, basemap_id, **state)
        plain = screenshot(server, tmp_path)
        send_basemap(server, basemap_id, attribution=CREDIT, **state)
        assert np.array_equal(plain, screenshot(server, tmp_path))


def test_screenshot_without_basemap_has_no_credit(server: ServerMonitor, tmp_path: Path) -> None:
    server.create_data_viewer()
    # Nothing but the black background
    assert not screenshot(server, tmp_path).any()


def test_screenshot_follows_the_visibility_of_a_draped_basemap(
    server: ServerMonitor, dataset_factory: Callable[..., str], tmp_path: Path
) -> None:
    basemap_id = apply_basemap(server, dataset_factory)
    relief_id = "00000000000000000000000000relief"
    dataset_factory(data_id=relief_id, viewable_file="basemap.vtp", viewer_elements_type="polygons")
    call(server, "mesh.register", {"id": relief_id, "name": "relief"})
    server.add_to_viewer(relief_id)
    call(server, "mesh.basemap_drape", {"id": basemap_id, "data_ids": [relief_id]})

    def set_visibility(*, visibility: bool) -> None:
        params = {"viewer_id": "viewer_1", "id": basemap_id, "visibility": visibility}
        call(server, "mesh.visibility", params)

    def render() -> None:
        call(server, "viewer.render", {"viewer_id": "viewer_1"})

    render()
    shown = screenshot(server, tmp_path)
    set_visibility(visibility=False)
    render()
    hidden = screenshot(server, tmp_path)
    assert not np.array_equal(shown, hidden)

    set_visibility(visibility=True)
    send_basemap(server, basemap_id, attribution=CREDIT)
    render()
    credited = screenshot(server, tmp_path)
    assert_only_bottom_left_differs(shown, credited)
    # Captures without a render in between
    set_visibility(visibility=False)
    assert np.array_equal(screenshot(server, tmp_path), hidden)
    set_visibility(visibility=True)
    assert np.array_equal(screenshot(server, tmp_path), credited)


def test_screenshot_keeps_the_legend_clear_of_the_credit(
    server: ServerMonitor, dataset_factory: Callable[..., str], tmp_path: Path
) -> None:
    basemap_id = apply_basemap(server, dataset_factory)
    size = {"width": 400, "height": 300}
    plain = screenshot(server, tmp_path, **size)
    send_basemap(server, basemap_id, attribution=STACKED_CREDIT)
    credited = screenshot(server, tmp_path, **size)
    credit_rows, _ = np.nonzero((credited != plain).any(axis=2))

    hat_id = "12345678901234567890123456789012"
    dataset_factory(data_id=hat_id, viewable_file="hat.vtp", viewer_elements_type="polygons")
    call(server, "mesh.register", {"id": hat_id, "name": "hat"})
    server.add_to_viewer(hat_id)
    attribute = {
        "viewer_id": "viewer_1",
        "id": hat_id,
        "name": "lambert2SG",
        "item": 0,
        "points": [0.0, 0, 0, 1.0, 1.0, 1.0, 0, 0],
        "minimum": 0.0,
        "maximum": 1.0,
    }
    call(server, "mesh.polygons.attribute.vertex.attribute", attribute)
    # Without credit the capture draws the legend as the live view does
    send_basemap(server, basemap_id)
    normal = screenshot(server, tmp_path, **size)
    send_basemap(server, basemap_id, attribution=STACKED_CREDIT)
    raised = screenshot(server, tmp_path, **size)
    legend_pixels, _ = np.nonzero((raised != credited).any(axis=2))
    assert credit_rows.max() < legend_pixels.min()
    assert legend_pixels.max() < size["height"] - 1
    send_basemap(server, basemap_id)
    assert np.array_equal(screenshot(server, tmp_path, **size), normal)


def test_the_first_render_of_a_viewer_can_be_a_capture(
    server: ServerMonitor, dataset_factory: Callable[..., str], tmp_path: Path
) -> None:
    apply_basemap(server, dataset_factory, attribution=CREDIT)
    # No image is pushed for this viewer: its window has no size yet
    call(server, "viewer.create_viewer", {"viewer_id": "viewer_2"})
    first = screenshot(server, tmp_path, viewer_id="viewer_2")
    assert np.array_equal(first, screenshot(server, tmp_path, viewer_id="viewer_2"))
