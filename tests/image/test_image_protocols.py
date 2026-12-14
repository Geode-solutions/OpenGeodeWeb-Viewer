import logging
from typing import TYPE_CHECKING

import pytest
from vtkmodules.vtkCommonCore import VTK_COLOR_MODE_DIRECT_SCALARS
from vtkmodules.vtkIOXML import vtkXMLImageDataReader

from opengeodeweb_viewer.rpc.image.image_protocols import VtkImageView
from opengeodeweb_viewer.rpc.mesh.mesh_protocols import VtkMeshView
from opengeodeweb_viewer.rpc.viewer.viewer_protocols import VtkViewerView
from tests.image.image_helpers import (
    assert_between,
    hat_bar_colors,
    hat_bar_pixel,
    image_colors_around,
    image_id,
    image_rpc,
    image_viewer,
    missing_data,
    register_image_2d,
    register_image_3d,
    screenshot_center,
    screenshot_pixel,
    take_screenshot,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.conftest import ServerMonitor


def test_register_image_2d(server: ServerMonitor, dataset_factory: Callable[..., str]) -> None:
    register_image_2d(server, dataset_factory)
    assert server.compare_image("image/register.jpeg")


def test_register_image_2d_true_colors(
    server: ServerMonitor, dataset_factory: Callable[..., str]
) -> None:
    register_image_2d(server, dataset_factory)
    screenshot = take_screenshot(server)
    assert_between(screenshot_pixel(screenshot, *hat_bar_pixel(screenshot)), hat_bar_colors())


def test_register_image_3d(server: ServerMonitor, dataset_factory: Callable[..., str]) -> None:
    register_image_3d(server, dataset_factory)
    assert server.compare_image("image/register_3d.jpeg")


def test_register_image_3d_true_colors(
    server: ServerMonitor, dataset_factory: Callable[..., str]
) -> None:
    register_image_3d(server, dataset_factory)
    screenshot = take_screenshot(server)
    pixel = screenshot_pixel(screenshot, *screenshot_center(screenshot))
    # The camera looks down on the top face, its center lies between the points (1|2, 1, 1)
    assert_between(pixel, image_colors_around("raster_image_3d.vti", range(1, 3), range(1, 2), 1))


def test_image_visibility(server: ServerMonitor, dataset_factory: Callable[..., str]) -> None:
    register_image_2d(server, dataset_factory)
    server.call(
        image_rpc("visibility"), [{"viewer_id": "viewer_1", "id": image_id, "visibility": False}]
    )
    assert server.compare_image("image/visibility.jpeg")
    server.call(
        image_rpc("visibility"), [{"viewer_id": "viewer_1", "id": image_id, "visibility": True}]
    )
    assert server.compare_image("image/register.jpeg")


def test_image_opacity(server: ServerMonitor, dataset_factory: Callable[..., str]) -> None:
    register_image_2d(server, dataset_factory)
    server.call(image_rpc("opacity"), [{"viewer_id": "viewer_1", "id": image_id, "opacity": 0.3}])
    assert server.compare_image("image/opacity.jpeg")


def test_deregister_image(server: ServerMonitor, dataset_factory: Callable[..., str]) -> None:
    register_image_2d(server, dataset_factory)
    server.call(image_rpc("deregister"), [{"id": image_id}])
    assert server.compare_image("image/deregister.jpeg")


def test_image_is_not_pickable(server: ServerMonitor, dataset_factory: Callable[..., str]) -> None:
    register_image_2d(server, dataset_factory)
    screenshot = take_screenshot(server)
    x, y = hat_bar_pixel(screenshot)
    # The image is drawn under the picked pixel
    assert_between(screenshot_pixel(screenshot, x, y), hat_bar_colors())
    rpc = VtkViewerView.viewer_prefix + VtkViewerView.viewer_schemas_dict["picked_ids"]["rpc"]
    server.call(rpc, [{"viewer_id": "viewer_1", "x": x, "y": y, "ids": [image_id]}])
    assert server.get_result(rpc)["array_ids"] == []


def test_image_visibility_keeps_scalar_bar_hidden(monkeypatch: pytest.MonkeyPatch) -> None:
    view = VtkImageView()
    viewer_object = image_viewer(view, monkeypatch, "image")
    view.set_visibility("viewer_1", image_id, visibility=False)
    view.set_visibility("viewer_1", image_id, visibility=True)
    assert not viewer_object.scalar_bar.GetVisibility()


def test_mesh_visibility_shows_its_scalar_bar(monkeypatch: pytest.MonkeyPatch) -> None:
    view = VtkMeshView()
    viewer_object = image_viewer(view, monkeypatch, "mesh")
    view.set_visibility("viewer_1", image_id, visibility=False)
    view.set_visibility("viewer_1", image_id, visibility=True)
    assert viewer_object.scalar_bar.GetVisibility()


def test_image_actor_shows_unlit_unpickable_colors(monkeypatch: pytest.MonkeyPatch) -> None:
    view = VtkImageView()
    viewer_object = image_viewer(view, monkeypatch, "image")
    assert viewer_object.mapper.GetScalarVisibility()
    assert viewer_object.mapper.GetColorMode() == VTK_COLOR_MODE_DIRECT_SCALARS
    assert not viewer_object.actor.GetProperty().GetLighting()
    assert not viewer_object.actor.GetPickable()


@pytest.mark.parametrize("view_class", [VtkImageView, VtkMeshView])
def test_register_error_names_the_view(
    view_class: type[VtkImageView | VtkMeshView],
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    view = view_class()
    monkeypatch.setattr(view, "get_viewer_data", missing_data)
    with (
        caplog.at_level(logging.ERROR, logger="opengeodeweb_viewer.object.object_methods"),
        pytest.raises(LookupError),
    ):
        view.register_dataset("missing", "missing", vtkXMLImageDataReader())
    assert f"Error registering missing ({view_class.__name__})" in caplog.text
