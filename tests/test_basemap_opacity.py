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
from opengeodeweb_viewer.basemap_pipeline import compose
from opengeodeweb_viewer.rpc.mesh.mesh_protocols import VtkMeshView
from opengeodeweb_viewer.rpc.mesh.schemas.basemap_layers import BasemapLayers, Layer
from opengeodeweb_viewer.rpc.model.surfaces.schemas.color import Color, ColorMode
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
    add_detail,
    add_viewer,
    color_at,
    draw,
    horizon_share,
    rectangle,
    relief_view,
    set_map,
    surfaces_model,
    turned_map,
)

if TYPE_CHECKING:
    from pathlib import Path

    from opengeodeweb_viewer.viewer import Viewer

# The relief at 50 % and its map at 50 % each let half of what is below be seen
THROUGH_BOTH = 0.25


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
    assert horizon_share(view, viewer, ON_RIGHT) == pytest.approx(0.8 * 0.8, abs=0.02)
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

    def set_alpha(alpha: float) -> None:
        view.apply_color(
            Color(
                block_ids=[2],
                color_mode=ColorMode.CONSTANT,
                id="model",
                viewer_id="viewer_1",
                color=ColorRGBA(red=255, green=255, blue=255, alpha=alpha),
            )
        )

    set_alpha(0.5)
    assert horizon_share(view, viewer, ON_LEFT) == pytest.approx(THROUGH_BOTH, abs=0.02)
    assert color_at(draw(view, viewer), ON_RIGHT) == list(GREEN[:3])
    set_alpha(0)
    image = draw(view, viewer)
    assert color_at(image, ON_LEFT) == [255, 0, 0]
    assert color_at(image, ON_RIGHT) == list(GREEN[:3])
    set_alpha(0.5)
    # Exploded blocks keep their opacity
    view.set_explode(viewer, ["model"], 0.5)
    draw(view, viewer)
    assert sorted(drape_opacities(viewer)) == [0.5, 1.0]
    view.set_explode(viewer, ["model"], 0)
    set_alpha(1)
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
