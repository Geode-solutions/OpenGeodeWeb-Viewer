"""A map draped on a transparent data lets the data below be seen."""

from __future__ import annotations

# Standard library imports
from typing import TYPE_CHECKING

# Third party imports
import numpy as np
import pytest
from vtkmodules.util.numpy_support import numpy_to_vtk, vtk_to_numpy

# Local application imports
from opengeodeweb_viewer.basemap_attribution import shown_attribution
from opengeodeweb_viewer.basemap_pipeline import compose, update_basemaps
from opengeodeweb_viewer.rpc.mesh.mesh_protocols import VtkMeshView
from opengeodeweb_viewer.rpc.mesh.schemas.basemap_layers import BasemapLayers, Layer
from opengeodeweb_viewer.rpc.viewer.schemas.clipping_planes import Plane
from opengeodeweb_viewer.rpc.viewer.schemas.threshold import Attribute, Location
from opengeodeweb_viewer.schema_types import ColorRGBA
from tests.basemap_compose_helpers import SHAPE
from tests.basemap_drape_helpers import basemap_plane
from tests.basemap_opacity_helpers import (
    BLUE,
    GREEN,
    ON_DETAIL,
    ON_LEFT,
    ON_RIGHT,
    add_basemap,
    add_detail,
    add_viewer,
    color_at,
    display_moved,
    draw,
    horizon_share,
    picked,
    rectangle,
    relief_view,
    set_block_opacity,
    set_map,
    set_relief_opacity,
    surfaces_model,
    transparent_view,
    turned_map,
    uv_rectangle,
    with_moved_points,
)

if TYPE_CHECKING:
    from pathlib import Path

    from opengeodeweb_viewer.viewer import Viewer

# A blue relief at 50 % over the red horizon, without and with its green map
BARE, MAPPED = [128, 0, 128], [128, 128, 0]
ON_BOTH = pytest.mark.parametrize("model", [False, True], ids=["mesh", "model"])
# An opaque map hides its relief at any opacity: at 50 %, half of what is below is seen
THROUGH_BOTH = 0.5


def drape_opacities(viewer: Viewer, data_id: str = "basemap") -> list[float]:
    drapes = viewer.objects[data_id].drape_actors.values()
    return [actor.GetProperty().GetOpacity() for actor in drapes]


def test_each_data_gives_its_opacity_to_the_map_draped_on_it(tmp_path: Path) -> None:
    view, viewer = relief_view(tmp_path)
    # At full opacity, one actor drapes every data
    assert drape_opacities(viewer) == []
    opaque = draw(view, viewer)
    assert drape_opacities(viewer) == [1.0]
    assert color_at(opaque, ON_LEFT) == color_at(opaque, ON_RIGHT) == list(GREEN[:3])

    view.set_opacity("viewer_1", "left", 0.5)
    assert horizon_share(view, viewer, ON_LEFT) == pytest.approx(THROUGH_BOTH, abs=0.02)
    assert color_at(draw(view, viewer), ON_RIGHT) == list(GREEN[:3])

    view.set_opacity("viewer_1", "right", 0.2)
    assert sorted(drape_opacities(viewer)) == [0.5, 1.0]
    assert horizon_share(view, viewer, ON_LEFT) == pytest.approx(THROUGH_BOTH, abs=0.02)
    assert horizon_share(view, viewer, ON_RIGHT) == pytest.approx(0.8, abs=0.02)
    assert sorted(drape_opacities(viewer)) == [0.2, 0.5]

    for data_id in ("left", "right"):
        view.set_opacity("viewer_1", data_id, 1)
    np.testing.assert_array_equal(draw(view, viewer), opaque)


def test_the_alpha_of_a_color_is_the_opacity_of_the_data(tmp_path: Path) -> None:
    view, viewer = relief_view(tmp_path)
    draw(view, viewer)
    view.set_color("viewer_1", "left", ColorRGBA(red=255, green=255, blue=255, alpha=0.5))
    assert horizon_share(view, viewer, ON_LEFT) == pytest.approx(THROUGH_BOTH, abs=0.02)


def test_the_opacity_of_the_map_multiplies_with_the_one_of_the_data(tmp_path: Path) -> None:
    view, viewer = relief_view(tmp_path)
    set_map(view, "basemap", GREEN, ["left", "right", "horizon"], opacity=0.5)
    view.set_opacity("viewer_1", "left", 0.5)
    assert horizon_share(view, viewer, ON_LEFT) == pytest.approx(0.5 * 0.75, abs=0.02)


def test_each_viewer_has_its_own_opacity(tmp_path: Path) -> None:
    view, viewer = relief_view(tmp_path)
    other_viewer = add_viewer(view, "viewer_2")
    draw(view, viewer)
    opaque = draw(view, other_viewer)
    view.set_opacity("viewer_1", "left", 0.5)
    assert horizon_share(view, viewer, ON_LEFT) == pytest.approx(THROUGH_BOTH, abs=0.02)
    np.testing.assert_array_equal(draw(view, other_viewer), opaque)
    assert other_viewer.objects["basemap"].actor.GetVisibility()


def test_a_transparent_relief_keeps_its_clipping(tmp_path: Path) -> None:
    view, viewer = relief_view(tmp_path)
    view.set_opacity("viewer_1", "left", 0.5)
    planes = [Plane(normal=[1, 0, 0], origin=[5, 0, 0])]
    view.set_clipping_planes(viewer, ["left"], planes)
    assert horizon_share(view, viewer, ON_LEFT) == pytest.approx(THROUGH_BOTH, abs=0.02)
    assert horizon_share(view, viewer, ON_DETAIL) == pytest.approx(1, abs=0.02)


def test_each_surface_of_a_model_has_its_own_opacity(tmp_path: Path) -> None:
    model = surfaces_model([rectangle(0, 10, 0), rectangle(10, 20, 3)])
    view, viewer = relief_view(tmp_path, {"model": model})
    opaque = draw(view, viewer)

    set_block_opacity(view, "model", 0.5)
    assert horizon_share(view, viewer, ON_LEFT) == pytest.approx(THROUGH_BOTH, abs=0.02)
    assert color_at(draw(view, viewer), ON_RIGHT) == list(GREEN[:3])
    set_block_opacity(view, "model", 0)
    image = draw(view, viewer)
    assert color_at(image, ON_LEFT) == [255, 0, 0]
    assert color_at(image, ON_RIGHT) == list(GREEN[:3])
    set_block_opacity(view, "model", 0.5)
    # Exploded blocks keep their opacity
    view.set_explode(viewer, ["model"], 0.5)
    draw(view, viewer)
    assert sorted(drape_opacities(viewer)) == [0.5, 1.0]
    view.set_explode(viewer, ["model"], 0)
    set_block_opacity(view, "model", 1)
    np.testing.assert_array_equal(draw(view, viewer), opaque)


def test_an_opacity_slider_keeps_the_drapes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    view, viewer = relief_view(tmp_path, {"left": rectangle(0, 20, 0)})
    add_detail(view, tmp_path)
    opaque = draw(view, viewer)
    view.set_opacity("viewer_1", "left", 0.5)
    draw(view, viewer)
    # Long on a large relief
    with monkeypatch.context() as patch:
        for name in ("shown_top_surfaces", "drape_polydata", "cut_window"):
            patch.delattr(f"opengeodeweb_viewer.basemap_pipeline.{name}")
        view.set_opacity("viewer_1", "left", 0.4)
        draw(view, viewer)
    assert drape_opacities(viewer) == drape_opacities(viewer, "detail") == [0.4]
    view.set_opacity("viewer_1", "left", 1)
    np.testing.assert_array_equal(draw(view, viewer), opaque)


def test_a_data_draped_alone_comes_back_to_full_opacity(tmp_path: Path) -> None:
    view, viewer = relief_view(tmp_path, {"left": rectangle(0, 20, 0)})
    opaque = draw(view, viewer)
    view.set_opacity("viewer_1", "left", 0.5)
    draw(view, viewer)
    view.set_opacity("viewer_1", "left", 1)
    np.testing.assert_array_equal(draw(view, viewer), opaque)


def test_a_removed_data_leaves_no_drape(tmp_path: Path) -> None:
    view, viewer = relief_view(tmp_path)
    draw(view, viewer)
    view.set_opacity("viewer_1", "left", 0.5)
    draw(view, viewer)
    renderer = viewer.renderer
    drapes = list(viewer.objects["basemap"].drape_actors.values())
    assert [renderer.HasViewProp(drape) for drape in drapes] == [1, 1]
    for data_id in ("left", "right", "horizon"):
        view.remove_object(viewer, data_id)
    draw(view, viewer)
    assert drape_opacities(viewer) == []
    assert [renderer.HasViewProp(drape) for drape in drapes] == [0, 0]


def flat_maps_shown(viewer: Viewer) -> list[int]:
    return [
        viewer.objects[data_id].actor.GetVisibility()
        for data_id in ("basemap", "detail")
        if data_id in viewer.objects
    ]


def test_the_flat_maps_hide_while_a_draped_data_is_transparent(tmp_path: Path) -> None:
    view, viewer = relief_view(tmp_path)
    add_detail(view, tmp_path)
    opaque = draw(view, viewer)
    assert flat_maps_shown(viewer) == [1, 1]
    view.set_opacity("viewer_1", "left", 0.5)
    draw(view, viewer)
    assert flat_maps_shown(viewer) == [0, 0]
    # A transparent data out of sight hides nothing: the opaque one is draped alone
    view.set_visibility("viewer_1", "left", visibility=False)
    draw(view, viewer)
    assert flat_maps_shown(viewer) == [1, 1]
    view.set_visibility("viewer_1", "left", visibility=True)
    view.set_opacity("viewer_1", "left", 1)
    np.testing.assert_array_equal(draw(view, viewer), opaque)


def test_the_map_of_a_data_at_opacity_zero_is_not_drawn(tmp_path: Path) -> None:
    view, viewer = relief_view(tmp_path, {"left": rectangle(0, 20, 0)})
    add_detail(view, tmp_path)
    database = view.get_data_base()
    for data_id in ("basemap", "detail"):
        basemap = database[data_id].basemap
        assert basemap is not None
        basemap.attribution = data_id
    opaque = draw(view, viewer)
    view.set_opacity("viewer_1", "left", 0.01)
    almost_gone = draw(view, viewer)
    assert shown_attribution(database, viewer) == "basemap | detail"

    view.set_opacity("viewer_1", "left", 0)
    gone = draw(view, viewer)
    # No jump: the horizon below stays bare, without flat map around it
    np.testing.assert_allclose(gone.astype(int), almost_gone.astype(int), atol=6)
    assert color_at(gone, ON_LEFT) == [255, 0, 0]
    assert flat_maps_shown(viewer) == [0, 0]
    assert shown_attribution(database, viewer) == ""

    # Only hiding the data makes it absent: the map goes on the horizon
    view.set_visibility("viewer_1", "left", visibility=False)
    assert color_at(draw(view, viewer), ON_LEFT) == list(GREEN[:3])
    assert flat_maps_shown(viewer) == [1, 1]
    assert shown_attribution(database, viewer) == "basemap | detail"
    view.set_visibility("viewer_1", "left", visibility=True)
    np.testing.assert_array_equal(draw(view, viewer), gone)

    view.set_opacity("viewer_1", "left", 0.01)
    np.testing.assert_array_equal(draw(view, viewer), almost_gone)
    view.set_opacity("viewer_1", "left", 1)
    np.testing.assert_array_equal(draw(view, viewer), opaque)


def test_without_visible_data_the_flat_map_is_the_whole_map(tmp_path: Path) -> None:
    view, viewer = relief_view(tmp_path)
    for data_id in ("left", "right", "horizon"):
        view.set_opacity("viewer_1", data_id, 0)
        view.set_visibility("viewer_1", data_id, visibility=False)
    assert color_at(draw(view, viewer), ON_LEFT) == list(GREEN[:3])
    assert drape_opacities(viewer) == []


def test_a_detail_replaces_the_map_under_it_on_a_transparent_data(tmp_path: Path) -> None:
    view, viewer = relief_view(tmp_path)
    view.set_opacity("viewer_1", "left", 0.5)
    without_detail = draw(view, viewer)
    add_detail(view, tmp_path)
    with_detail = draw(view, viewer)
    assert color_at(with_detail, ON_DETAIL)[2] > color_at(without_detail, ON_DETAIL)[2]
    # No more opaque than the map around it
    assert horizon_share(view, viewer, ON_DETAIL) == pytest.approx(THROUGH_BOTH, abs=0.02)
    # In the color of the basemap, neither the detail nor its edge can be told
    set_map(view, "detail", GREEN, [], detail_of="basemap")
    np.testing.assert_allclose(draw(view, viewer), without_detail, atol=1)


@pytest.mark.parametrize("opacity", [0.5, 0.8])
def test_a_detail_turned_in_the_crs_of_the_project_leaves_no_gap(
    tmp_path: Path, opacity: float
) -> None:
    # The maps are rectangles in Web Mercator, turned in most of the other CRSs
    view, viewer = relief_view(tmp_path, basemap=turned_map(-15, 15))
    view.set_opacity("viewer_1", "left", opacity)
    view.set_opacity("viewer_1", "right", opacity)
    without_detail = draw(view, viewer)
    add_detail(view, tmp_path, turned_map(-3, 4))
    draw(view, viewer)
    assert len(viewer.objects["detail"].drape_actors) == 1
    set_map(view, "detail", GREEN, [], detail_of="basemap")
    np.testing.assert_allclose(draw(view, viewer), without_detail, atol=1)


@pytest.mark.parametrize("state", ["empty tile", "hidden", "no map"])
def test_the_basemap_shows_where_a_detail_does_not(tmp_path: Path, state: str) -> None:
    view, viewer = relief_view(tmp_path)
    view.set_opacity("viewer_1", "left", 0.5)
    without_detail = draw(view, viewer)
    add_detail(view, tmp_path)
    detail = view.get_data_base()["detail"].basemap
    assert detail is not None
    detail.attribution = "detail"
    draw(view, viewer)
    assert shown_attribution(view.get_data_base(), viewer) == "detail"
    if state == "hidden":
        view.set_visibility("viewer_1", "detail", visibility=False)
    else:
        image = detail.images["source"]
        image[0 if state == "empty tile" else slice(None), 0] = 0
        compose(detail, SHAPE)
        view.mark_basemaps_dirty()
    np.testing.assert_array_equal(draw(view, viewer), without_detail)
    assert shown_attribution(view.get_data_base(), viewer) == ""


def test_a_cropped_detail_stays_on_a_transparent_data(tmp_path: Path) -> None:
    view, viewer = relief_view(tmp_path)
    view.set_opacity("viewer_1", "left", 0.5)
    add_detail(view, tmp_path)
    with_detail = draw(view, viewer)
    set_map(view, "detail", BLUE, [], detail_of="basemap", crop=True)
    np.testing.assert_array_equal(draw(view, viewer), with_detail)


def test_a_detail_over_the_whole_relief_is_credited_alone(tmp_path: Path) -> None:
    view, viewer = relief_view(tmp_path, {"left": rectangle(0, 20, 0)})
    add_detail(view, tmp_path, basemap_plane())
    database = view.get_data_base()
    for data_id in ("basemap", "detail"):
        basemap = database[data_id].basemap
        assert basemap is not None
        basemap.attribution = data_id
    draw(view, viewer)
    assert shown_attribution(database, viewer) == "basemap | detail"
    view.set_opacity("viewer_1", "left", 0.5)
    draw(view, viewer)
    assert shown_attribution(database, viewer) == "detail"


def test_new_layers_give_the_place_of_the_detail_back_to_the_basemap(tmp_path: Path) -> None:
    view, viewer = relief_view(tmp_path)
    view.set_opacity("viewer_1", "left", 0.5)
    without_detail = draw(view, viewer)
    add_detail(view, tmp_path)
    draw(view, viewer)
    mesh_view = VtkMeshView()
    mesh_view.coreServer = view.coreServer
    layer = Layer(crop=False, map="map", opacity=1.0, visible=False)
    # Past the RPC, which refuses the short ids of these tests
    VtkMeshView.mesh_basemap_layers.__wrapped__(  # type: ignore[attr-defined]
        mesh_view, BasemapLayers(id="detail", layers=[layer])
    )
    np.testing.assert_array_equal(draw(view, viewer), without_detail)


def test_a_transparent_relief_keeps_its_threshold(tmp_path: Path) -> None:
    left = rectangle(0, 10, 0)
    east = numpy_to_vtk(vtk_to_numpy(left.GetPoints().GetData())[:, 0], deep=True)  # type: ignore[no-untyped-call]
    east.SetName("east")
    left.GetPointData().AddArray(east)
    view, viewer = relief_view(tmp_path, {"left": left, "right": rectangle(10, 20, 3)})
    view.set_opacity("viewer_1", "left", 0.5)
    threshold = Attribute(item=0, location=Location.POINT, maximum=5.0, minimum=0.0, name="east")
    view.set_threshold(viewer, ["left"], [threshold])
    assert horizon_share(view, viewer, ON_LEFT) == pytest.approx(THROUGH_BOTH, abs=0.02)
    assert horizon_share(view, viewer, ON_DETAIL) == pytest.approx(1, abs=0.02)


def test_a_cropped_map_takes_the_opacity_of_the_data(tmp_path: Path) -> None:
    view, viewer = relief_view(tmp_path)
    set_map(view, "basemap", GREEN, ["left", "right", "horizon"], crop=True)
    opaque = draw(view, viewer)
    view.set_opacity("viewer_1", "left", 0.5)
    assert horizon_share(view, viewer, ON_LEFT) == pytest.approx(THROUGH_BOTH, abs=0.02)
    assert color_at(draw(view, viewer), ON_RIGHT) == list(GREEN[:3])
    assert flat_maps_shown(viewer) == [0]
    view.set_opacity("viewer_1", "left", 1)
    np.testing.assert_array_equal(draw(view, viewer), opaque)


@ON_BOTH
def test_the_map_keeps_its_color_below_full_opacity(tmp_path: Path, *, model: bool) -> None:
    relief = rectangle(0, 20, 0)
    view, viewer = relief_view(tmp_path, {"left": surfaces_model([relief]) if model else relief})
    add_detail(view, tmp_path)
    for opacity, on_base, on_detail in (
        (1.0, [0, 255, 0], [0, 0, 255]),
        (0.99, [3, 252, 0], [3, 0, 252]),
        (0.5, [128, 128, 0], [128, 0, 128]),
    ):
        if model:
            set_block_opacity(view, "left", opacity)
        else:
            view.set_color("viewer_1", "left", ColorRGBA(red=0, green=0, blue=255, alpha=opacity))
        image = draw(view, viewer)
        assert color_at(image, ON_LEFT) == pytest.approx(on_base, abs=3)
        assert color_at(image, ON_DETAIL) == pytest.approx(on_detail, abs=3)


def test_a_surface_shows_its_color_where_its_map_lets_it_be_seen(tmp_path: Path) -> None:
    view, viewer = relief_view(tmp_path)
    for state in ("transparent map", "map smaller than the relief"):
        if state == "transparent map":
            set_map(view, "basemap", GREEN, ["left", "right", "horizon"], opacity=0.5)
        else:
            view, viewer = relief_view(tmp_path, basemap=uv_rectangle(1, 9))
        view.set_color("viewer_1", "left", ColorRGBA(red=0, green=0, blue=255, alpha=0.5))
        assert color_at(draw(view, viewer), ON_LEFT)[2] > 30


def test_a_surface_hidden_by_its_map_can_still_be_picked(tmp_path: Path) -> None:
    model = surfaces_model([rectangle(10, 20, 3)])
    view, viewer = relief_view(tmp_path, {"left": rectangle(0, 10, 0), "right": model})
    view.set_opacity("viewer_1", "left", 0.5)
    set_block_opacity(view, "right", 0.5)
    draw(view, viewer)
    assert picked(viewer, ON_LEFT) == ["left", "left"]
    assert picked(viewer, ON_RIGHT) == ["right", "right"]


def test_a_detail_under_a_transparent_map_is_drawn(tmp_path: Path) -> None:
    view, viewer = relief_view(tmp_path)
    add_detail(view, tmp_path)
    detail = view.get_data_base()["detail"].basemap
    assert detail is not None
    # As a map at 80 % under roads: the alpha varies, no pixel is empty
    detail.images["source"][..., 3] = [[204, 255], [204, 204]]
    compose(detail, SHAPE)
    view.set_opacity("viewer_1", "left", 0.99)
    draw(view, viewer)
    assert drape_opacities(viewer, "detail") == [0.99]


def test_a_second_detail_under_a_whole_one_logs_no_error(
    tmp_path: Path, capfd: pytest.CaptureFixture[str]
) -> None:
    view, viewer = relief_view(tmp_path, {"left": rectangle(0, 20, 0)})
    add_detail(view, tmp_path)
    add_detail(view, tmp_path, basemap_plane(), "whole")
    view.set_opacity("viewer_1", "left", 0.5)
    capfd.readouterr()
    draw(view, viewer)
    assert drape_opacities(viewer) == drape_opacities(viewer, "detail") == []
    assert drape_opacities(viewer, "whole") == [0.5]
    assert "ERR" not in capfd.readouterr().err


def test_a_basemap_added_again_draws_its_own_drapes(tmp_path: Path) -> None:
    view, viewer = relief_view(tmp_path)
    add_detail(view, tmp_path)
    view.set_opacity("viewer_1", "left", 0.5)
    expected = draw(view, viewer)
    old = list(viewer.objects["detail"].drape_actors.values())
    view.remove_object(viewer, "basemap")
    view.add_object(viewer, "basemap")
    np.testing.assert_array_equal(draw(view, viewer), expected)
    new = list(viewer.objects["detail"].drape_actors.values())
    renderer = viewer.renderer
    assert [renderer.HasViewProp(actor) for actor in new] == [1]
    assert all(actor in new for actor in old if renderer.HasViewProp(actor))


def test_a_basemap_without_texture_keeps_nothing(tmp_path: Path) -> None:
    view, viewer = relief_view(tmp_path)
    view.set_opacity("viewer_1", "left", 0.5)
    draw(view, viewer)
    basemap = view.get_data_base()["basemap"].basemap
    assert basemap is not None
    basemap.full_texture = None
    view.mark_basemaps_dirty()
    draw(view, viewer)
    viewer_object = viewer.objects["basemap"]
    assert viewer_object.draped_surfaces == {}
    assert viewer_object.shared_drapes == {}
    assert viewer_object.top_surfaces == []


def test_a_detail_away_from_the_relief_is_clipped_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    view, viewer = relief_view(tmp_path)
    add_detail(view, tmp_path, uv_rectangle(25, 29))
    draw(view, viewer)
    monkeypatch.delattr("opengeodeweb_viewer.basemap_pipeline.clipped_to_bounds")
    view.mark_basemaps_dirty()
    draw(view, viewer)
    assert drape_opacities(viewer, "detail") == []


def test_the_vertices_of_a_surface_hidden_by_its_map_stay(tmp_path: Path) -> None:
    view, viewer = relief_view(tmp_path)
    viewer.renderer.GetActiveCamera().Elevation(-50)
    view.set_points_size("viewer_1", "left", 8)
    drawn = []
    for opacity in (1.0, 0.99):
        view.set_opacity("viewer_1", "left", opacity)
        images = []
        for visibility in (False, True):
            view.set_points_visibility("viewer_1", "left", visibility=visibility)
            images.append(draw(view, viewer).astype(int))
        drawn.append(int((abs(images[1] - images[0]) > 50).any(axis=2).sum()))
    assert drawn[0] > 500
    assert drawn[1] == pytest.approx(drawn[0], rel=0.2)


@ON_BOTH
def test_a_surface_gets_its_color_back_without_its_map(tmp_path: Path, *, model: bool) -> None:
    relief = rectangle(0, 20, 0)
    view, viewer = relief_view(tmp_path, {"left": surfaces_model([relief]) if model else relief})
    view.set_color("viewer_1", "left", ColorRGBA(red=0, green=0, blue=255, alpha=0.5))
    if model:
        set_block_opacity(view, "left", 0.5)
    draw(view, viewer)
    view.set_visibility("viewer_1", "basemap", visibility=False)
    hidden = color_at(draw(view, viewer), ON_LEFT)
    view.set_visibility("viewer_1", "basemap", visibility=True)
    draw(view, viewer)
    view.remove_object(viewer, "basemap")
    assert hidden == pytest.approx([128, 0, 128], abs=3)
    assert color_at(draw(view, viewer), ON_LEFT) == hidden


@ON_BOTH
def test_a_basemap_built_again_keeps_the_opacity_of_the_relief(
    tmp_path: Path, *, model: bool
) -> None:
    view, viewer = transparent_view(tmp_path, 0.5, model=model)
    draw(view, viewer)
    for former, rebuilt in (("basemap", "second"), ("second", "third")):
        add_basemap(view, tmp_path, rebuilt, ["left", "horizon"])
        # The front draws the new one before it discards the former one
        draw(view, viewer)
        view.deregister_dataset(former)
        assert color_at(draw(view, viewer), ON_LEFT) == pytest.approx(MAPPED, abs=3)
        assert drape_opacities(viewer, rebuilt) == [0.5]
    view.deregister_dataset("third")
    assert color_at(draw(view, viewer), ON_LEFT) == pytest.approx(BARE, abs=3)


@ON_BOTH
def test_two_basemaps_share_a_relief(tmp_path: Path, *, model: bool) -> None:
    view, viewer = transparent_view(tmp_path, 0.5, model=model)
    bases = ("basemap", "second")
    add_basemap(view, tmp_path, "second", ["left", "horizon"])
    draw(view, viewer)

    set_relief_opacity(view, 0.2, model=model)
    draw(view, viewer)
    assert [drape_opacities(viewer, base) for base in bases] == [[0.2], [0.2]]
    for base in bases:
        view.set_visibility("viewer_1", base, visibility=False)
    assert color_at(draw(view, viewer), ON_LEFT) == pytest.approx([204, 0, 51], abs=3)

    for base in bases:
        view.set_visibility("viewer_1", base, visibility=True)
    draw(view, viewer)
    set_relief_opacity(view, 0.5, model=model)
    draw(view, viewer)
    for base in bases:
        view.remove_object(viewer, base)
    assert color_at(draw(view, viewer), ON_LEFT) == pytest.approx(BARE, abs=3)


@ON_BOTH
def test_an_update_run_twice_changes_nothing(tmp_path: Path, *, model: bool) -> None:
    view, viewer = transparent_view(tmp_path, 0.5, model=model)
    add_basemap(view, tmp_path, "second", ["left", "horizon"])
    other = add_viewer(view, "viewer_2")
    images = []
    for _ in range(3):
        update_basemaps(view.get_data_base(), viewer)
        update_basemaps(view.get_data_base(), other)
        images.append(draw(view, viewer))
    np.testing.assert_array_equal(images[1], images[0])
    np.testing.assert_array_equal(images[2], images[0])
    assert drape_opacities(viewer) == drape_opacities(viewer, "second") == [0.5]
    assert drape_opacities(other) == [1.0]


@pytest.mark.parametrize("filtering", ["clipping", "threshold", "shrink"])
def test_the_grid_follows_a_filtered_relief_with_its_vertices(
    tmp_path: Path, filtering: str
) -> None:
    relief = rectangle(0, 20, 0)
    east = numpy_to_vtk(
        vtk_to_numpy(relief.GetPoints().GetData())[:, 0].astype(float),  # type: ignore[no-untyped-call]
        deep=True,
    )
    east.SetName("east")
    relief.GetPointData().AddArray(east)
    view, viewer = relief_view(tmp_path, {"left": relief})
    view.set_visibility("viewer_1", "horizon", visibility=False)
    view.set_points_visibility("viewer_1", "left", visibility=True)
    view.set_opacity("viewer_1", "left", 0.5)
    draw(view, viewer)
    view.fit_grid_scale(viewer)
    before = viewer.grid_scale.GetBounds()
    if filtering == "clipping":
        plane = Plane(normal=[1.0, 0.0, 0.0], origin=[10.0, 0.0, 0.0])
        view.set_clipping_planes(viewer, ["left"], [plane])
    elif filtering == "threshold":
        kept = Attribute(item=0, location=Location.POINT, maximum=10, minimum=0, name="east")
        view.set_threshold(viewer, ["left"], [kept])
    else:
        view.set_shrink(viewer, ["left"], 0.5)
    after = viewer.grid_scale.GetBounds()
    assert after == viewer.objects["left"].actor.GetBounds()
    assert after[1] < before[1]


@ON_BOTH
def test_a_relief_at_opacity_zero_is_picked_as_without_a_map(
    tmp_path: Path, *, model: bool
) -> None:
    view, viewer = transparent_view(tmp_path, 0, model=model)
    draw(view, viewer)
    mapped = picked(viewer, ON_LEFT)
    view.remove_object(viewer, "basemap")
    draw(view, viewer)
    assert mapped == picked(viewer, ON_LEFT)


def test_a_block_without_opacity_still_follows_its_model(tmp_path: Path) -> None:
    view, viewer = relief_view(tmp_path, {"left": surfaces_model([rectangle(0, 20, 0)])})
    viewer.objects["left"].actor.GetProperty().SetColor(0, 0, 1)
    view.set_opacity("viewer_1", "left", 0.5)
    draw(view, viewer)
    view.remove_object(viewer, "basemap")
    assert color_at(draw(view, viewer), ON_LEFT) == pytest.approx(BARE, abs=3)
    view.set_opacity("viewer_1", "left", 0.2)
    assert color_at(draw(view, viewer), ON_LEFT) == pytest.approx([204, 0, 51], abs=3)


@ON_BOTH
@pytest.mark.parametrize("opacity", [1.0, 0.5])
def test_the_map_follows_a_relief_displayed_in_another_crs(
    tmp_path: Path, opacity: float, *, model: bool
) -> None:
    relief = with_moved_points(rectangle(0, 10, 0), 10)
    view, viewer = relief_view(tmp_path, {"left": surfaces_model([relief]) if model else relief})
    # The flat map would be drawn where the relief is not
    view.set_opacity("viewer_1", "horizon", 0)
    set_map(view, "basemap", GREEN, ["left"], crop=True)
    set_relief_opacity(view, opacity, model=model)
    drawn = [0, round(255 * opacity), 0]
    image = draw(view, viewer)
    assert color_at(image, ON_LEFT) == pytest.approx(drawn, abs=3)
    assert color_at(image, ON_RIGHT) == [0, 0, 0]
    display_moved(view, "left")
    image = draw(view, viewer)
    assert color_at(image, ON_LEFT) == [0, 0, 0]
    assert color_at(image, ON_RIGHT) == pytest.approx(drawn, abs=3)
    # The relief itself is there too
    view.remove_object(viewer, "basemap")
    image = draw(view, viewer)
    assert color_at(image, ON_LEFT) == [0, 0, 0]
    assert color_at(image, ON_RIGHT) == pytest.approx([0, 0, 255 * opacity], abs=3)


def test_only_data_under_a_map_rebuild_it_in_another_crs(tmp_path: Path) -> None:
    reliefs = {
        data_id: with_moved_points(rectangle(start, start + 10, 0), 5)
        for data_id, start in (("left", 0), ("right", 10))
    }
    view, viewer = relief_view(tmp_path, {**reliefs})
    set_map(view, "basemap", GREEN, ["left"])
    other = add_viewer(view, "viewer_2")
    view.remove_object(other, "left")
    for shown in (viewer, other):
        draw(view, shown)
    display_moved(view, "right")
    assert (viewer.basemaps_dirty, other.basemaps_dirty) == (False, False)
    display_moved(view, "left")
    assert (viewer.basemaps_dirty, other.basemaps_dirty) == (True, False)
