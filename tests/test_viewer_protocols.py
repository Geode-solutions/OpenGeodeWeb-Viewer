import logging
from typing import TYPE_CHECKING

# Standard library imports
import pytest

from opengeodeweb_viewer.rpc.mesh.mesh_protocols import VtkMeshView
from opengeodeweb_viewer.rpc.mesh.points.attribute.vertex.points_attribute_vertex_protocols import (
    VtkMeshPointsAttributeVertexView,
)

# Third party imports
# Local application imports
from opengeodeweb_viewer.rpc.viewer.viewer_protocols import VtkViewerView

# Local application imports
from tests.mesh.points.attribute.vertex.test_points_attribute_vertex_protocols import (
    test_register as test_register_points,
)
from tests.mesh.test_mesh_protocols import test_register_mesh
from tests.viewer_protocols_helpers import png_size, take_sized_screenshot

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.conftest import ServerMonitor

# Local constants
logger = logging.getLogger(__name__)


mesh_id = "12345678901234567890123456789012"


def show_mesh(server: ServerMonitor, dataset_factory: Callable[..., str]) -> None:
    server.create_viewer()
    register_hat(server, dataset_factory, mesh_id)
    viewer_rpc(server, "add_to_viewer", {"viewer_id": "viewer_1", "id": mesh_id})


def test_reset_visualization(server: ServerMonitor) -> None:
    server.create_viewer()
    server.call(
        VtkViewerView.viewer_prefix
        + VtkViewerView.viewer_schemas_dict["reset_visualization"]["rpc"],
        [{"viewer_id": "viewer_1"}],
    )
    assert server.compare_image("viewer/reset_visualization.jpeg")


def test_reset_camera(server: ServerMonitor) -> None:
    server.create_viewer()
    server.call(
        VtkViewerView.viewer_prefix + VtkViewerView.viewer_schemas_dict["reset_camera"]["rpc"],
        [{"viewer_id": "viewer_1"}],
    )
    assert server.compare_image("viewer/reset_camera.jpeg")


def test_set_viewer_background_color(server: ServerMonitor) -> None:
    server.create_viewer()
    server.call(
        VtkViewerView.viewer_prefix
        + VtkViewerView.viewer_schemas_dict["set_background_color"]["rpc"],
        [{"viewer_id": "viewer_1", "color": {"red": 0, "green": 0, "blue": 255}}],
    )
    assert server.compare_image("viewer/set_background_color.jpeg")


BRAND_HIGHLIGHT_COLORS = {
    "color": {"red": 244, "green": 136, "blue": 48},
    "outline_color": {"red": 71, "green": 37, "blue": 10},
    "surfaces_color": {"red": 244, "green": 136, "blue": 48},
    "lines_color": {"red": 30, "green": 30, "blue": 30},
    "corners_color": {"red": 71, "green": 37, "blue": 10},
}
SET_HIGHLIGHT_COLORS = (
    VtkViewerView.viewer_prefix + VtkViewerView.viewer_schemas_dict["set_highlight_colors"]["rpc"]
)
MESH_HIGHLIGHT = VtkMeshView.mesh_prefix + VtkMeshView.mesh_schemas_dict["highlight"]["rpc"]


def test_set_highlight_colors_restyles_loaded_data(
    server: ServerMonitor, dataset_factory: Callable[..., str]
) -> None:
    test_register_mesh(server, dataset_factory)
    server.call(MESH_HIGHLIGHT, [{"viewer_id": "viewer_1", "id": mesh_id, "visibility": True}])

    server.call(SET_HIGHLIGHT_COLORS, [BRAND_HIGHLIGHT_COLORS])

    assert server.compare_image("viewer/set_highlight_colors.jpeg")


def test_set_text_style(server: ServerMonitor, dataset_factory: Callable[..., str]) -> None:
    test_grid_scale(server, dataset_factory)
    server.call(
        VtkViewerView.viewer_prefix + VtkViewerView.viewer_schemas_dict["set_text_style"]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "color": {"red": 255, "green": 0, "blue": 0},
                "font_family": "courier",
                "opacity": 0.5,
            }
        ],
    )
    assert server.compare_image("viewer/set_text_style.jpeg")


def test_set_text_style_then_attribute(
    server: ServerMonitor, dataset_factory: Callable[..., str]
) -> None:
    test_reset_visualization(server)
    server.call(
        VtkViewerView.viewer_prefix + VtkViewerView.viewer_schemas_dict["set_text_style"]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "color": {"red": 255, "green": 0, "blue": 0},
                "font_family": "times",
                "opacity": 1.0,
            }
        ],
    )
    test_register_points(server, dataset_factory)
    server.call(
        VtkMeshPointsAttributeVertexView.mesh_points_attribute_vertex_prefix
        + VtkMeshPointsAttributeVertexView.mesh_points_attribute_vertex_schemas_dict["attribute"][
            "rpc"
        ],
        [
            {
                "viewer_id": "viewer_1",
                "id": mesh_id,
                "name": "lambert2SG",
                "item": 0,
                "points": [0.0, 0, 0, 1.0, 1.0, 1.0, 0, 0],
                "minimum": 0.0,
                "maximum": 1.0,
                "no_data_color": {"red": 128, "green": 128, "blue": 128, "alpha": 1.0},
            }
        ],
    )
    assert server.compare_image("viewer/set_text_style_then_attribute.jpeg")


def test_get_point_position(server: ServerMonitor, dataset_factory: Callable[..., str]) -> None:
    show_mesh(server, dataset_factory)

    server.call(
        VtkViewerView.viewer_prefix
        + VtkViewerView.viewer_schemas_dict["get_point_position"]["rpc"],
        [{"viewer_id": "viewer_1", "x": 0, "y": 0}],
    )
    result = server.get_result(
        VtkViewerView.viewer_prefix + VtkViewerView.viewer_schemas_dict["get_point_position"]["rpc"]
    )
    if result is None:
        return
    if not isinstance(result, dict):
        pytest.fail(f"Result is not a dict: {result!r}")
    assert "x" in result, f"No 'x' in result: {result}"
    assert "y" in result, f"No 'y' in result: {result}"
    assert "z" in result, f"No 'z' in result: {result}"
    x = result["x"]
    y = result["y"]
    z = result["z"]
    assert type(x) is float
    assert type(y) is float
    assert type(z) is float


def test_take_screenshot(server: ServerMonitor, dataset_factory: Callable[..., str]) -> None:
    show_mesh(server, dataset_factory)

    # Take a screenshot with background jpg
    server.call(
        VtkViewerView.viewer_prefix + VtkViewerView.viewer_schemas_dict["take_screenshot"]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "filename": "take_screenshot_with_background",
                "output_extension": "jpg",
                "include_background": True,
            }
        ],
    )

    blob = server.get_result(
        VtkViewerView.viewer_prefix + VtkViewerView.viewer_schemas_dict["take_screenshot"]["rpc"]
    )["blob"]
    assert type(blob) is bytes

    first_image_path = server.test_output_dir / "test.jpg"
    first_image_path.write_bytes(blob)
    second_image_path = server.images_dir_path / "viewer/take_screenshot_with_background.jpg"

    assert server.images_diff(first_image_path, second_image_path) == 0.0

    # Take a screenshot without background png
    server.call(
        VtkViewerView.viewer_prefix + VtkViewerView.viewer_schemas_dict["take_screenshot"]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "filename": "take_screenshot_without_background",
                "output_extension": "png",
                "include_background": False,
            }
        ],
    )

    blob = server.get_result(
        VtkViewerView.viewer_prefix + VtkViewerView.viewer_schemas_dict["take_screenshot"]["rpc"]
    )["blob"]
    assert type(blob) is bytes

    first_image_path = server.test_output_dir / "test.png"
    first_image_path.write_bytes(blob)
    second_image_path = server.images_dir_path / "viewer/take_screenshot_without_background.png"

    assert server.images_diff(first_image_path, second_image_path) == 0.0

    # Take a screenshot with background png
    server.call(
        VtkViewerView.viewer_prefix + VtkViewerView.viewer_schemas_dict["take_screenshot"]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "filename": "take_screenshot_with_background",
                "output_extension": "png",
                "include_background": True,
            }
        ],
    )

    blob = server.get_result(
        VtkViewerView.viewer_prefix + VtkViewerView.viewer_schemas_dict["take_screenshot"]["rpc"]
    )["blob"]
    assert type(blob) is bytes

    first_image_path = server.test_output_dir / "test.png"
    first_image_path.write_bytes(blob)
    second_image_path = server.images_dir_path / "viewer/take_screenshot_with_background.png"

    assert server.images_diff(first_image_path, second_image_path) == 0.0


def test_take_screenshot_custom_size(
    server: ServerMonitor, dataset_factory: Callable[..., str]
) -> None:
    show_mesh(server, dataset_factory)

    original_width, original_height = png_size(take_sized_screenshot(server))

    assert png_size(
        take_sized_screenshot(server, width=original_width * 2, height=original_height * 2)
    ) == (
        original_width * 2,
        original_height * 2,
    )

    # The window size is restored: a screenshot without size has the original dimensions again
    assert png_size(take_sized_screenshot(server)) == (original_width, original_height)


def test_picked_ids(server: ServerMonitor, dataset_factory: Callable[..., str]) -> None:

    show_mesh(server, dataset_factory)

    server.call(
        VtkViewerView.viewer_prefix + VtkViewerView.viewer_schemas_dict["picked_ids"]["rpc"],
        [{"viewer_id": "viewer_1", "x": 0, "y": 0, "ids": ["00000000000000000000000123456789"]}],
    )
    response = server.get_rpc_response(
        VtkViewerView.viewer_prefix + VtkViewerView.viewer_schemas_dict["picked_ids"]["rpc"]
    )
    logger.info("picked_ids response: %r", response)
    if "result" not in response:
        logger.warning("No 'result' key in picked_ids response: %r", response)
        return
    result = response["result"]
    if result is None:
        logger.warning("picked_ids result is None")
        return
    if not isinstance(result, dict):
        logger.warning("picked_ids result is not a dict: %r", result)
        return
    assert "array_ids" in result
    array_ids = result["array_ids"]
    assert isinstance(array_ids, list)


def test_grid_scale(server: ServerMonitor, dataset_factory: Callable[..., str]) -> None:
    data_id = "00000000000000000000000123456789"
    server.create_viewer()
    server.call(
        VtkViewerView.viewer_prefix
        + VtkViewerView.viewer_schemas_dict["reset_visualization"]["rpc"],
        [{"viewer_id": "viewer_1"}],
    )
    assert server.compare_image("viewer/reset_visualization.jpeg")
    register_hat(server, dataset_factory, data_id)
    viewer_rpc(server, "add_to_viewer", {"viewer_id": "viewer_1", "id": data_id})
    assert server.compare_image("viewer/register_hat.jpeg")

    server.call(
        VtkViewerView.viewer_prefix + VtkViewerView.viewer_schemas_dict["grid_scale"]["rpc"],
        [{"viewer_id": "viewer_1", "visibility": True}],
    )
    assert server.compare_image("viewer/grid_scale_on.jpeg")


def test_grid_scale_after_clipping_removal(
    server: ServerMonitor, dataset_factory: Callable[..., str]
) -> None:
    data_id = "00000000000000000000000123456789"
    server.create_viewer()
    server.call(
        VtkViewerView.viewer_prefix
        + VtkViewerView.viewer_schemas_dict["reset_visualization"]["rpc"],
        [{"viewer_id": "viewer_1"}],
    )
    register_hat(server, dataset_factory, data_id)
    viewer_rpc(server, "add_to_viewer", {"viewer_id": "viewer_1", "id": data_id})
    assert server.compare_image("viewer/register_hat.jpeg")

    clipping_planes_rpc = (
        VtkViewerView.viewer_prefix + VtkViewerView.viewer_schemas_dict["clipping_planes"]["rpc"]
    )
    server.call(
        clipping_planes_rpc,
        [
            {
                "viewer_id": "viewer_1",
                "ids": [data_id],
                "planes": [{"origin": [0.0, 0.0, 0.0], "normal": [1.0, 0.0, 0.0]}],
            }
        ],
    )
    assert not server.compare_image("viewer/register_hat.jpeg")
    server.call(
        VtkViewerView.viewer_prefix + VtkViewerView.viewer_schemas_dict["grid_scale"]["rpc"],
        [{"viewer_id": "viewer_1", "visibility": True}],
    )
    assert not server.compare_image("viewer/grid_scale_on.jpeg")

    server.call(clipping_planes_rpc, [{"viewer_id": "viewer_1", "ids": [data_id], "planes": []}])
    assert server.compare_image("viewer/grid_scale_on.jpeg")


def test_axes(server: ServerMonitor) -> None:

    test_reset_visualization(server)

    server.call(
        VtkViewerView.viewer_prefix + VtkViewerView.viewer_schemas_dict["axes"]["rpc"],
        [{"viewer_id": "viewer_1", "visibility": False}],
    )

    assert server.compare_image("viewer/axes_off.jpeg")


def test_set_orientation_widget_compass(server: ServerMonitor) -> None:
    test_reset_visualization(server)
    server.call(
        VtkViewerView.viewer_prefix + VtkViewerView.viewer_schemas_dict["set_text_style"]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "color": {"red": 255, "green": 0, "blue": 0},
                "font_family": "arial",
                "opacity": 1.0,
            }
        ],
    )
    server.call(
        VtkViewerView.viewer_prefix
        + VtkViewerView.viewer_schemas_dict["set_orientation_widget"]["rpc"],
        [{"viewer_id": "viewer_1", "marker": "compass"}],
    )
    assert server.compare_image("viewer/orientation_widget_compass.jpeg")


def test_set_text_style_after_compass(server: ServerMonitor) -> None:
    test_reset_visualization(server)
    server.call(
        VtkViewerView.viewer_prefix
        + VtkViewerView.viewer_schemas_dict["set_orientation_widget"]["rpc"],
        [{"viewer_id": "viewer_1", "marker": "compass"}],
    )
    server.call(
        VtkViewerView.viewer_prefix + VtkViewerView.viewer_schemas_dict["set_text_style"]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "color": {"red": 255, "green": 0, "blue": 0},
                "font_family": "arial",
                "opacity": 1.0,
            }
        ],
    )
    assert server.compare_image("viewer/orientation_widget_compass.jpeg")


def test_orientation_widget_keeps_visibility(server: ServerMonitor) -> None:
    test_reset_visualization(server)
    server.call(
        VtkViewerView.viewer_prefix + VtkViewerView.viewer_schemas_dict["axes"]["rpc"],
        [{"viewer_id": "viewer_1", "visibility": False}],
    )
    server.call(
        VtkViewerView.viewer_prefix
        + VtkViewerView.viewer_schemas_dict["set_orientation_widget"]["rpc"],
        [{"viewer_id": "viewer_1", "marker": "compass"}],
    )
    assert server.compare_image("viewer/axes_off.jpeg")


def test_set_orientation_widget_none(server: ServerMonitor) -> None:
    test_reset_visualization(server)
    orientation_widget_rpc = (
        VtkViewerView.viewer_prefix
        + VtkViewerView.viewer_schemas_dict["set_orientation_widget"]["rpc"]
    )
    server.call(orientation_widget_rpc, [{"viewer_id": "viewer_1", "marker": "none"}])
    assert server.compare_image("viewer/axes_off.jpeg")

    server.call(orientation_widget_rpc, [{"viewer_id": "viewer_1", "marker": "axes"}])
    assert server.compare_image("viewer/reset_visualization.jpeg")


def test_orientation_widget_none_keeps_visibility(server: ServerMonitor) -> None:
    test_reset_visualization(server)
    orientation_widget_rpc = (
        VtkViewerView.viewer_prefix
        + VtkViewerView.viewer_schemas_dict["set_orientation_widget"]["rpc"]
    )
    server.call(orientation_widget_rpc, [{"viewer_id": "viewer_1", "marker": "none"}])
    server.call(
        VtkViewerView.viewer_prefix + VtkViewerView.viewer_schemas_dict["axes"]["rpc"],
        [{"viewer_id": "viewer_1", "visibility": False}],
    )
    assert server.compare_image("viewer/axes_off.jpeg")

    server.call(orientation_widget_rpc, [{"viewer_id": "viewer_1", "marker": "axes"}])
    assert server.compare_image("viewer/axes_off.jpeg")


def test_update_camera(server: ServerMonitor, dataset_factory: Callable[..., str]) -> None:
    show_mesh(server, dataset_factory)

    camera_options = {
        "focal_point": [-0.034399999999999986, 2.4513515, -0.10266900000000012],
        "view_up": [0.48981180389508683, 0.8647097694977263, -0.11118188386706776],
        "position": [-17.277630202755162, 13.419047188880267, 9.232808007244259],
        "view_angle": 30.0,
        "clipping_range": [11.403438348232822, 36.44815678922037],
    }

    server.call(
        VtkViewerView.viewer_prefix + VtkViewerView.viewer_schemas_dict["update_camera"]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "camera_options": camera_options,
            }
        ],
    )
    assert server.compare_image("viewer/update_camera.jpeg")


def test_render(server: ServerMonitor, dataset_factory: Callable[..., str]) -> None:
    show_mesh(server, dataset_factory)

    camera_options = {
        "focal_point": [-0.034399999999999986, 2.4513515, -0.10266900000000012],
        "view_up": [0.48981180389508683, 0.8647097694977263, -0.11118188386706776],
        "position": [-17.277630202755162, 13.419047188880267, 9.232808007244259],
        "view_angle": 30.0,
        "clipping_range": [11.403438348232822, 36.44815678922037],
    }

    server.call(
        VtkViewerView.viewer_prefix + VtkViewerView.viewer_schemas_dict["update_camera"]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "camera_options": camera_options,
            }
        ],
    )

    server.call(
        VtkViewerView.viewer_prefix + VtkViewerView.viewer_schemas_dict["render"]["rpc"],
        [{"viewer_id": "viewer_1"}],
    )

    assert server.compare_image("viewer/render.jpeg")


def test_set_z_scaling(server: ServerMonitor, dataset_factory: Callable[..., str]) -> None:
    server.create_viewer()
    dataset_factory(
        data_id="00000000000000000000000123456789",
        viewable_file="polygon_attribute.vtp",
        viewer_elements_type="polygons",
    )
    server.call(
        VtkMeshView.mesh_prefix + VtkMeshView.mesh_schemas_dict["register"]["rpc"],
        [{"id": "00000000000000000000000123456789", "name": "hat.vtp"}],
    )
    server.get_result(VtkMeshView.mesh_prefix + VtkMeshView.mesh_schemas_dict["register"]["rpc"])
    viewer_rpc(
        server, "add_to_viewer", {"viewer_id": "viewer_1", "id": "00000000000000000000000123456789"}
    )
    assert server.compare_image("viewer/polygon_attribute.jpeg")

    dataset_factory(
        data_id="00000000000000000000000987654321",
        viewable_file="vertex_attribute.vtp",
        viewer_elements_type="polygons",
    )
    server.call(
        VtkMeshView.mesh_prefix + VtkMeshView.mesh_schemas_dict["register"]["rpc"],
        [{"id": "00000000000000000000000987654321", "name": "vertex_attribute.vtp"}],
    )
    server.get_result(VtkMeshView.mesh_prefix + VtkMeshView.mesh_schemas_dict["register"]["rpc"])
    viewer_rpc(
        server, "add_to_viewer", {"viewer_id": "viewer_1", "id": "00000000000000000000000987654321"}
    )
    assert server.compare_image("viewer/vertex_and_polygon_attribute.jpeg")

    camera_options = {
        "focal_point": [6.05, 5.7, 1.5],
        "view_up": [-0.019853719211915175, 0.9994261532466464, 0.02744438084681784],
        "position": [-19.898328271321652, 5.221831172558093, 0.1417477620371277],
        "view_angle": 30.0,
        "clipping_range": [20.16946812228507, 31.94497749971925],
    }

    server.call(
        VtkViewerView.viewer_prefix + VtkViewerView.viewer_schemas_dict["update_camera"]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "camera_options": camera_options,
            }
        ],
    )

    server.call(
        VtkViewerView.viewer_prefix + VtkViewerView.viewer_schemas_dict["set_z_scaling"]["rpc"],
        [{"viewer_id": "viewer_1", "z_scale": 2.5}],
    )
    assert server.compare_image("viewer/set_z_scaling.jpeg")


def test_combined_scaling_and_grid(
    server: ServerMonitor, dataset_factory: Callable[..., str]
) -> None:
    server.create_viewer()
    server.call(
        VtkViewerView.viewer_prefix
        + VtkViewerView.viewer_schemas_dict["reset_visualization"]["rpc"],
        [{"viewer_id": "viewer_1"}],
    )
    assert server.compare_image("viewer/reset_visualization.jpeg")
    register_hat(server, dataset_factory, mesh_id)
    viewer_rpc(server, "add_to_viewer", {"viewer_id": "viewer_1", "id": mesh_id})
    assert server.compare_image("viewer/register_hat.jpeg")
    server.call(
        VtkViewerView.viewer_prefix + VtkViewerView.viewer_schemas_dict["grid_scale"]["rpc"],
        [{"viewer_id": "viewer_1", "visibility": True}],
    )
    assert server.compare_image("viewer/grid_scale_on.jpeg")
    server.call(
        VtkViewerView.viewer_prefix + VtkViewerView.viewer_schemas_dict["set_z_scaling"]["rpc"],
        [{"viewer_id": "viewer_1", "z_scale": 2.5}],
    )
    assert server.compare_image("viewer/combined_scaling_and_grid.jpeg")


def test_clipping_planes(server: ServerMonitor, dataset_factory: Callable[..., str]) -> None:
    show_mesh(server, dataset_factory)
    server.call(
        VtkViewerView.viewer_prefix + VtkViewerView.viewer_schemas_dict["clipping_planes"]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "ids": [mesh_id],
                "planes": [
                    {
                        "origin": [0.0, 0.0, 0.0],
                        "normal": [1.0, 0.0, 1.0],
                        "color": {"red": 230, "green": 56, "blue": 54, "alpha": 0.5},
                    }
                ],
            }
        ],
    )
    assert server.compare_image("viewer/clipping_planes.jpeg")


def test_shrink(server: ServerMonitor, dataset_factory: Callable[..., str]) -> None:
    show_mesh(server, dataset_factory)
    server.call(
        VtkViewerView.viewer_prefix + VtkViewerView.viewer_schemas_dict["shrink"]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "ids": [mesh_id],
                "shrink_factor": 0.8,
            }
        ],
    )
    assert server.compare_image("viewer/shrink.jpeg")


def test_shrink_stays_in_its_viewer(
    server: ServerMonitor, dataset_factory: Callable[..., str]
) -> None:
    show_mesh(server, dataset_factory)
    server.create_viewer("viewer_2")
    viewer_rpc(server, "add_to_viewer", {"viewer_id": "viewer_2", "id": mesh_id})
    server.call(
        VtkViewerView.viewer_prefix + VtkViewerView.viewer_schemas_dict["shrink"]["rpc"],
        [{"viewer_id": "viewer_1", "ids": [mesh_id], "shrink_factor": 0.8}],
    )
    # The filter is on the data of its viewer only: the other viewer is not shrunk
    assert server.compare_image("viewer/shrink.jpeg", "viewer_1")
    assert not server.compare_image("viewer/shrink.jpeg", "viewer_2")


def test_explode_mesh(server: ServerMonitor, dataset_factory: Callable[..., str]) -> None:
    show_mesh(server, dataset_factory)
    server.call(
        VtkViewerView.viewer_prefix + VtkViewerView.viewer_schemas_dict["explode"]["rpc"],
        [{"viewer_id": "viewer_1", "ids": [mesh_id], "explode_factor": 0.5}],
    )
    assert server.compare_image("viewer/add_to_viewer.jpeg")


def test_clipping_then_shrink(server: ServerMonitor, dataset_factory: Callable[..., str]) -> None:
    show_mesh(server, dataset_factory)
    server.call(
        VtkViewerView.viewer_prefix + VtkViewerView.viewer_schemas_dict["clipping_planes"]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "ids": [mesh_id],
                "planes": [
                    {
                        "origin": [0.0, 0.0, 0.0],
                        "normal": [1.0, 0.0, 0.0],
                    }
                ],
            }
        ],
    )
    server.call(
        VtkViewerView.viewer_prefix + VtkViewerView.viewer_schemas_dict["shrink"]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "ids": [mesh_id],
                "shrink_factor": 0.8,
            }
        ],
    )
    assert server.compare_image("viewer/clipping_then_shrink.jpeg")


def test_shrink_then_clipping(server: ServerMonitor, dataset_factory: Callable[..., str]) -> None:
    show_mesh(server, dataset_factory)
    server.call(
        VtkViewerView.viewer_prefix + VtkViewerView.viewer_schemas_dict["shrink"]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "ids": [mesh_id],
                "shrink_factor": 0.8,
            }
        ],
    )
    server.call(
        VtkViewerView.viewer_prefix + VtkViewerView.viewer_schemas_dict["clipping_planes"]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "ids": [mesh_id],
                "planes": [
                    {
                        "origin": [0.0, 0.0, 0.0],
                        "normal": [1.0, 0.0, 0.0],
                    }
                ],
            }
        ],
    )
    assert server.compare_image("viewer/clipping_then_shrink.jpeg")


def test_ruler(server: ServerMonitor) -> None:
    server.create_viewer()
    server.call(
        VtkViewerView.viewer_prefix
        + VtkViewerView.viewer_schemas_dict["reset_visualization"]["rpc"],
        [{"viewer_id": "viewer_1"}],
    )
    server.call(
        VtkViewerView.viewer_prefix + VtkViewerView.viewer_schemas_dict["ruler"]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "points": [[-0.2, -0.2, 0.0], [0.2, 0.2, 0.0]],
            }
        ],
    )
    assert server.compare_image("viewer/ruler.jpeg")


def register_hat(
    server: ServerMonitor,
    dataset_factory: Callable[..., str],
    data_id: str = "00000000000000000000000123456789",
) -> str:
    dataset_factory(data_id=data_id, viewable_file="hat.vtp", viewer_elements_type="polygons")
    server.call(
        VtkMeshView.mesh_prefix + VtkMeshView.mesh_schemas_dict["register"]["rpc"],
        [{"id": data_id, "name": "hat.vtp"}],
    )
    server.get_result(VtkMeshView.mesh_prefix + VtkMeshView.mesh_schemas_dict["register"]["rpc"])
    return data_id


def viewer_rpc(server: ServerMonitor, name: str, params: dict[str, str]) -> dict[str, object]:
    rpc = VtkViewerView.viewer_prefix + VtkViewerView.viewer_schemas_dict[name]["rpc"]
    server.call(rpc, [params])
    return server.get_rpc_response(rpc)


def test_create_viewer(server: ServerMonitor) -> None:
    first_view_id = server.create_viewer()
    second_view_id = server.create_viewer("viewer_2")
    assert first_view_id != second_view_id


def test_add_to_viewer_shares_pipeline(
    server: ServerMonitor, dataset_factory: Callable[..., str]
) -> None:
    server.create_viewer()
    server.create_viewer("viewer_2")
    data_id = register_hat(server, dataset_factory)
    viewer_rpc(server, "add_to_viewer", {"viewer_id": "viewer_1", "id": data_id})
    viewer_rpc(server, "add_to_viewer", {"viewer_id": "viewer_2", "id": data_id})
    assert server.compare_image("viewer/add_to_viewer.jpeg", "viewer_1")
    assert server.compare_image("viewer/add_to_viewer.jpeg", "viewer_2")


def test_empty_viewer_stays_empty(
    server: ServerMonitor, dataset_factory: Callable[..., str]
) -> None:
    server.create_viewer()
    server.create_viewer("viewer_2")
    data_id = register_hat(server, dataset_factory)
    viewer_rpc(server, "add_to_viewer", {"viewer_id": "viewer_1", "id": data_id})
    assert server.compare_image("viewer/add_to_viewer.jpeg", "viewer_1")
    assert server.compare_image("viewer/reset_visualization.jpeg", "viewer_2")


def test_remove_from_viewer_keeps_data(
    server: ServerMonitor, dataset_factory: Callable[..., str]
) -> None:
    server.create_viewer()
    server.create_viewer("viewer_2")
    data_id = register_hat(server, dataset_factory)
    viewer_rpc(server, "add_to_viewer", {"viewer_id": "viewer_1", "id": data_id})
    viewer_rpc(server, "add_to_viewer", {"viewer_id": "viewer_2", "id": data_id})
    viewer_rpc(server, "remove_from_viewer", {"viewer_id": "viewer_1", "id": data_id})
    assert server.compare_image("viewer/reset_visualization.jpeg", "viewer_1")
    assert server.compare_image("viewer/add_to_viewer.jpeg", "viewer_2")


def test_delete_viewer(server: ServerMonitor, dataset_factory: Callable[..., str]) -> None:
    server.create_viewer()
    server.create_viewer("viewer_2")
    data_id = register_hat(server, dataset_factory)
    viewer_rpc(server, "delete_viewer", {"viewer_id": "viewer_2"})
    response = viewer_rpc(server, "add_to_viewer", {"viewer_id": "viewer_2", "id": data_id})
    assert "error" in response


def test_reset_viewers(server: ServerMonitor) -> None:
    server.create_viewer()
    server.create_viewer("viewer_2")
    viewer_rpc(server, "reset_viewers", {})
    response = viewer_rpc(server, "create_viewer", {"viewer_id": "viewer_1"})
    assert "error" not in response


def test_update_camera_only_moves_its_viewer(
    server: ServerMonitor, dataset_factory: Callable[..., str]
) -> None:
    server.create_viewer()
    server.create_viewer("viewer_2")
    data_id = register_hat(server, dataset_factory)
    viewer_rpc(server, "add_to_viewer", {"viewer_id": "viewer_1", "id": data_id})
    viewer_rpc(server, "add_to_viewer", {"viewer_id": "viewer_2", "id": data_id})
    camera_options = {
        "focal_point": [-0.034399999999999986, 2.4513515, -0.10266900000000012],
        "view_up": [0.48981180389508683, 0.8647097694977263, -0.11118188386706776],
        "position": [-17.277630202755162, 13.419047188880267, 9.232808007244259],
        "view_angle": 30.0,
        "clipping_range": [11.403438348232822, 36.44815678922037],
    }
    server.call(
        VtkViewerView.viewer_prefix + VtkViewerView.viewer_schemas_dict["update_camera"]["rpc"],
        [{"viewer_id": "viewer_2", "camera_options": camera_options}],
    )
    assert server.compare_image("viewer/add_to_viewer.jpeg", "viewer_1")
    assert server.compare_image("viewer/update_camera.jpeg", "viewer_2")


def test_remove_from_viewer_unknown_data_is_not_found(server: ServerMonitor) -> None:
    server.create_viewer()
    response = viewer_rpc(
        server,
        "remove_from_viewer",
        {"viewer_id": "viewer_1", "id": "00000000000000000000000123456789"},
    )
    assert "Data 00000000000000000000000123456789 is not in viewer_1" in str(response["error"])


def test_render_unknown_viewer_is_not_found(server: ServerMonitor) -> None:
    response = viewer_rpc(server, "render", {"viewer_id": "viewer_1"})
    assert "Viewer viewer_1 not found" in str(response["error"])
