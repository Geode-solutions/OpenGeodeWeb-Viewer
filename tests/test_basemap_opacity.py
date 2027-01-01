"""A map draped on a transparent data lets the data below be seen."""

from __future__ import annotations

# Standard library imports
from typing import TYPE_CHECKING

# Third party imports
import numpy as np
import pytest

# Local application imports
from opengeodeweb_viewer.rpc.model.surfaces.schemas.color import Color, ColorMode
from opengeodeweb_viewer.rpc.viewer.schemas.clipping_planes import Plane
from opengeodeweb_viewer.schema_types import ColorRGBA
from tests.basemap_opacity_helpers import (
    BLUE,
    GREEN,
    HORIZON_Z,
    ON_DETAIL,
    ON_LEFT,
    ON_RIGHT,
    add_detail,
    add_viewer,
    color_at,
    draw,
    flat_height,
    horizon_share,
    rectangle,
    relief_view,
    set_map,
    surfaces_model,
    uv_rectangle,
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

    view.set_opacity("viewer_1", "left", 0)
    assert horizon_share(view, viewer, ON_LEFT) == pytest.approx(1, abs=0.02)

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


def test_the_detail_follows_the_opacity_of_the_data(tmp_path: Path) -> None:
    view, viewer = relief_view(tmp_path)
    add_detail(view, tmp_path)
    opaque = draw(view, viewer)
    assert color_at(opaque, ON_DETAIL) == list(BLUE[:3])
    view.set_opacity("viewer_1", "left", 0.5)
    assert horizon_share(view, viewer, ON_DETAIL) > 0.1
    assert drape_opacities(viewer, "detail") == [0.5]
    assert flat_height(viewer, "detail") == flat_height(viewer) == HORIZON_Z
    view.set_opacity("viewer_1", "left", 1)
    np.testing.assert_array_equal(draw(view, viewer), opaque)


def test_the_flat_map_goes_under_the_lowest_data_seen_through_a_relief(tmp_path: Path) -> None:
    view, viewer = relief_view(tmp_path)
    draw(view, viewer)
    assert flat_height(viewer) == 0
    view.set_opacity("viewer_1", "right", 0.5)
    draw(view, viewer)
    assert flat_height(viewer) == HORIZON_Z
    # Only what is shown counts, draped or not
    view.set_visibility("viewer_1", "horizon", visibility=False)
    draw(view, viewer)
    assert flat_height(viewer) == 0
    view.set_visibility("viewer_1", "horizon", visibility=True)
    draw(view, viewer)
    assert flat_height(viewer) == HORIZON_Z
    view.set_opacity("viewer_1", "right", 1)
    draw(view, viewer)
    assert flat_height(viewer) == 0


def test_the_flat_map_follows_data_it_is_not_draped_on(tmp_path: Path) -> None:
    view, viewer = relief_view(tmp_path)
    set_map(view, "basemap", GREEN, ["left", "right"])
    view.set_opacity("viewer_1", "left", 0.5)
    draw(view, viewer)
    assert flat_height(viewer) == HORIZON_Z
    view.set_visibility("viewer_1", "horizon", visibility=False)
    draw(view, viewer)
    assert flat_height(viewer) == 0
    # Cut away whole, the data has no bounds
    view.set_visibility("viewer_1", "horizon", visibility=True)
    view.set_clipping_planes(viewer, ["horizon"], [Plane(normal=[1, 0, 0], origin=[-50, 0, 0])])
    draw(view, viewer)
    assert flat_height(viewer) == 0


def test_the_flat_map_hides_when_a_transparent_relief_covers_it(tmp_path: Path) -> None:
    view, viewer = relief_view(tmp_path, basemap=uv_rectangle(1, 9))
    add_detail(view, tmp_path)
    opaque = draw(view, viewer)
    flat_maps = [viewer.objects[data_id].actor for data_id in ("basemap", "detail")]
    assert [actor.GetVisibility() for actor in flat_maps] == [1, 1]
    # The relief next to it does not cover it
    view.set_opacity("viewer_1", "right", 0.5)
    draw(view, viewer)
    assert [actor.GetVisibility() for actor in flat_maps] == [1, 1]
    view.set_opacity("viewer_1", "left", 0.5)
    draw(view, viewer)
    assert [actor.GetVisibility() for actor in flat_maps] == [0, 0]
    for data_id in ("left", "right"):
        view.set_opacity("viewer_1", data_id, 1)
    np.testing.assert_array_equal(draw(view, viewer), opaque)
    assert [actor.GetVisibility() for actor in flat_maps] == [1, 1]


def test_each_viewer_has_its_own_opacity(tmp_path: Path) -> None:
    view, viewer = relief_view(tmp_path)
    other_viewer = add_viewer(view, "viewer_2")
    draw(view, viewer)
    opaque = draw(view, other_viewer)
    view.set_opacity("viewer_1", "left", 0.5)
    assert horizon_share(view, viewer, ON_LEFT) == pytest.approx(THROUGH_BOTH, abs=0.02)
    np.testing.assert_array_equal(draw(view, other_viewer), opaque)
    assert flat_height(other_viewer) == 0


def test_a_hidden_transparent_data_leaves_the_flat_map_in_its_place(tmp_path: Path) -> None:
    view, viewer = relief_view(tmp_path)
    view.set_visibility("viewer_1", "horizon", visibility=False)
    view.set_opacity("viewer_1", "left", 0.5)
    draw(view, viewer)
    view.set_visibility("viewer_1", "left", visibility=False)
    draw(view, viewer)
    assert drape_opacities(viewer) == [1.0]
    # Just under the only draped relief left
    assert flat_height(viewer) == 3
    # Nothing is draped twice, nor left behind
    view.set_visibility("viewer_1", "left", visibility=True)
    draw(view, viewer)
    assert sorted(drape_opacities(viewer)) == [0.5, 1.0]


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
    # Exploded blocks keep their opacity
    view.set_explode(viewer, ["model"], 0.5)
    draw(view, viewer)
    assert sorted(drape_opacities(viewer)) == [0.5, 1.0]
    view.set_explode(viewer, ["model"], 0)
    set_alpha(1)
    np.testing.assert_array_equal(draw(view, viewer), opaque)


def test_an_opacity_changes_neither_the_top_surfaces_nor_the_drapes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    view, viewer = relief_view(tmp_path, {"left": rectangle(0, 20, 0)})
    add_detail(view, tmp_path)
    draw(view, viewer)
    # Both are long on a large relief, and the opacity may come from a slider
    for name in ("shown_top_surfaces", "drape_polydata", "clipped_to_bounds"):
        monkeypatch.delattr(f"opengeodeweb_viewer.basemap_pipeline.{name}")
    view.set_opacity("viewer_1", "left", 0.5)
    draw(view, viewer)
    assert drape_opacities(viewer) == drape_opacities(viewer, "detail") == [0.5]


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
