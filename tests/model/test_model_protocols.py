from typing import TYPE_CHECKING

import pytest
from vtkmodules.vtkCommonExecutionModel import vtkTrivialProducer
from vtkmodules.vtkWebCore import vtkWebApplication

from opengeodeweb_viewer.rpc.generic.generic_protocols import VtkGenericView
from opengeodeweb_viewer.rpc.model.blocks.model_blocks_protocols import (
    VtkModelBlocksView,
)
from opengeodeweb_viewer.rpc.model.model_protocols import VtkModelView
from opengeodeweb_viewer.rpc.viewer.viewer_protocols import VtkViewerView
from opengeodeweb_viewer.viewer import Viewer
from opengeodeweb_viewer.vtk_pipeline import ViewerData, VtkPipeline
from tests.mesh.mesh_helpers import SharedObjects
from tests.vtk_pipeline_helpers import stacked_model

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.conftest import ServerMonitor

# Local constants
model_id = "12345678901234567890123456789012"


def test_register_model(server: ServerMonitor, dataset_factory: Callable[..., str]) -> None:

    dataset_factory(data_id=model_id, viewable_file="CrossSection.vtm")
    server.create_data_viewer()
    server.call(
        VtkModelView.model_prefix + VtkModelView.model_schemas_dict["register"]["rpc"],
        [{"id": model_id, "name": "cube.vtm"}],
    )
    server.add_to_viewer(model_id)
    assert server.compare_image("model/register.jpeg")


def test_register_model_cube(server: ServerMonitor, dataset_factory: Callable[..., str]) -> None:

    dataset_factory(data_id=model_id, viewable_file="cube.vtm")
    server.create_data_viewer()
    server.call(
        VtkModelView.model_prefix + VtkModelView.model_schemas_dict["register"]["rpc"],
        [{"id": model_id, "name": "cube.vtm"}],
    )
    server.add_to_viewer(model_id)
    assert server.compare_image("model/cube_register.jpeg")


def test_register_model_implicit_attribute(
    server: ServerMonitor, dataset_factory: Callable[..., str]
) -> None:

    dataset_factory(data_id=model_id, viewable_file="implicit_attribute.vtm")
    server.create_data_viewer()
    server.call(
        VtkModelView.model_prefix + VtkModelView.model_schemas_dict["register"]["rpc"],
        [{"id": model_id, "name": "implicit_attribute.vtm"}],
    )
    server.add_to_viewer(model_id)
    assert server.compare_image("model/implicit_attribute_register.jpeg")


def test_visibility_model(server: ServerMonitor, dataset_factory: Callable[..., str]) -> None:

    test_register_model(server, dataset_factory)

    server.call(
        VtkModelView.model_prefix + VtkModelView.model_schemas_dict["visibility"]["rpc"],
        [{"viewer_id": "viewer_1", "id": model_id, "visibility": False}],
    )
    assert server.compare_image("model/visibility.jpeg")


def test_deregister_model(server: ServerMonitor, dataset_factory: Callable[..., str]) -> None:

    test_register_model(server, dataset_factory)

    server.call(
        VtkModelView.model_prefix + VtkModelView.model_schemas_dict["deregister"]["rpc"],
        [{"id": model_id}],
    )
    assert server.compare_image("model/deregister.jpeg")


def test_get_blocks_bounds(server: ServerMonitor, dataset_factory: Callable[..., str]) -> None:

    test_register_model(server, dataset_factory)

    rpc = VtkModelView.model_prefix + "get_blocks_bounds"
    server.call(rpc, [{"viewer_id": "viewer_1", "id": model_id, "block_ids": [2]}])

    assert server.get_result(rpc) == {"bounds": [4.9, 4.9, 3.1, 3.1, 0.0, 0.0]}


def test_display_crs(server: ServerMonitor, dataset_factory: Callable[..., str]) -> None:
    dataset_factory(data_id=model_id, viewable_file="well.vtm", geode_object_type="Well")
    server.create_data_viewer()
    server.call(
        VtkModelView.model_prefix + VtkModelView.model_schemas_dict["register"]["rpc"],
        [{"id": model_id, "name": "well.vtm"}],
    )
    server.add_to_viewer(model_id)
    bounds_rpc = VtkModelView.model_prefix + "get_blocks_bounds"
    display_crs_rpc = VtkGenericView.generic_prefix + "display_crs"

    def well_bounds() -> list[float]:
        server.call(
            bounds_rpc, [{"viewer_id": "viewer_1", "id": model_id, "block_ids": list(range(10))}]
        )
        return server.get_result(bounds_rpc)["bounds"]

    # Native 1D coordinates: the measured depths along the x axis
    assert well_bounds() == [0.0, 40.0, 0.0, 0.0, 0.0, 0.0]

    server.call(display_crs_rpc, [{"id": model_id, "dimension": 3, "crs_name": "position_3D"}])
    position_bounds = well_bounds()
    assert position_bounds == [100.0, 112.0, 200.0, 200.0, 0.0, 16.0]

    server.call(display_crs_rpc, [{"id": model_id, "dimension": 3, "crs_name": "missing"}])
    assert well_bounds() == position_bounds

    server.call(display_crs_rpc, [{"id": model_id, "dimension": 1, "crs_name": "points"}])
    assert well_bounds() == [0.0, 40.0, 0.0, 0.0, 0.0, 0.0]


def test_display_crs_with_filter(
    server: ServerMonitor, dataset_factory: Callable[..., str]
) -> None:
    dataset_factory(data_id=model_id, viewable_file="well.vtm", geode_object_type="Well")
    server.create_data_viewer()
    server.call(
        VtkModelView.model_prefix + VtkModelView.model_schemas_dict["register"]["rpc"],
        [{"id": model_id, "name": "well.vtm"}],
    )
    server.add_to_viewer(model_id)
    server.call(
        VtkViewerView.viewer_prefix + VtkViewerView.viewer_schemas_dict["shrink"]["rpc"],
        [{"viewer_id": "viewer_1", "ids": [model_id], "shrink_factor": 0.8}],
    )
    server.call(
        VtkGenericView.generic_prefix + "display_crs",
        [{"id": model_id, "dimension": 3, "crs_name": "position_3D"}],
    )
    # What is rendered is the shrink filter output, which must follow the new points:
    # seen from the side, the trajectory goes from z = 0 to z = 16
    server.call(
        VtkViewerView.viewer_prefix + VtkViewerView.viewer_schemas_dict["update_camera"]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "camera_options": {
                    "focal_point": [106.0, 200.0, 8.0],
                    "view_up": [0.0, 0.0, 1.0],
                    "position": [106.0, 160.0, 8.0],
                    "view_angle": 30.0,
                    "clipping_range": [1.0, 100.0],
                },
            }
        ],
    )
    assert server.compare_image("model/display_crs_shrink.jpeg")


def test_get_blocks_bounds_follows_the_filters_of_the_viewer(
    server: ServerMonitor, dataset_factory: Callable[..., str]
) -> None:
    test_register_model_cube(server, dataset_factory)
    server.create_viewer("viewer_2")
    server.add_to_viewer(model_id, "viewer_2")
    server.call(
        VtkViewerView.viewer_prefix + VtkViewerView.viewer_schemas_dict["explode"]["rpc"],
        [{"viewer_id": "viewer_1", "ids": [model_id], "explode_factor": 1.0}],
    )

    rpc = VtkModelView.model_prefix + "get_blocks_bounds"
    server.call(rpc, [{"viewer_id": "viewer_1", "id": model_id, "block_ids": [48]}])
    exploded = server.get_result(rpc)["bounds"]
    server.call(rpc, [{"viewer_id": "viewer_2", "id": model_id, "block_ids": [48]}])
    unexploded = server.get_result(rpc)["bounds"]

    assert unexploded == pytest.approx([0, 10, 0, 10, 3, 10])
    assert exploded == pytest.approx([-2 / 3, 28 / 3, 0, 10, 161 / 30, 371 / 30])


def test_get_blocks_bounds_of_a_clipped_away_block(
    server: ServerMonitor, dataset_factory: Callable[..., str]
) -> None:
    test_register_model(server, dataset_factory)
    server.call(
        VtkViewerView.viewer_prefix + VtkViewerView.viewer_schemas_dict["clipping_planes"]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "ids": [model_id],
                "planes": [{"origin": [1000.0, 0.0, 0.0], "normal": [1.0, 0.0, 0.0]}],
            }
        ],
    )

    rpc = VtkModelView.model_prefix + "get_blocks_bounds"
    server.call(rpc, [{"viewer_id": "viewer_1", "id": model_id, "block_ids": [2]}])

    # Nothing left to look at: the block is where its data is
    assert server.get_result(rpc) == {"bounds": [4.9, 4.9, 3.1, 3.1, 0.0, 0.0]}


def test_get_blocks_bounds_of_unknown_blocks_is_not_found(
    server: ServerMonitor, dataset_factory: Callable[..., str]
) -> None:
    test_register_model(server, dataset_factory)

    rpc = VtkModelView.model_prefix + "get_blocks_bounds"
    server.call(rpc, [{"viewer_id": "viewer_1", "id": model_id, "block_ids": [100_000]}])

    assert "No bounds for the blocks [100000]" in str(server.get_rpc_response(rpc)["error"])


def test_model_cube_side_view(server: ServerMonitor, dataset_factory: Callable[..., str]) -> None:
    test_register_model_cube(server, dataset_factory)
    server.call(
        VtkViewerView.viewer_prefix + VtkViewerView.viewer_schemas_dict["update_camera"]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "camera_options": {
                    "focal_point": [5.0, 5.0, 7.5],
                    "view_up": [0.0, 0.0, 1.0],
                    "position": [40.0, -30.0, 20.0],
                    "view_angle": 30.0,
                    "clipping_range": [1.0, 100.0],
                },
            }
        ],
    )
    assert server.compare_image("model/cube_side_view.jpeg")


def test_model_explode(server: ServerMonitor, dataset_factory: Callable[..., str]) -> None:
    test_model_cube_side_view(server, dataset_factory)
    server.call(
        VtkViewerView.viewer_prefix + VtkViewerView.viewer_schemas_dict["explode"]["rpc"],
        [{"viewer_id": "viewer_1", "ids": [model_id], "explode_factor": 1.0}],
    )
    assert server.compare_image("model/explode.jpeg")


def test_model_explode_removed(server: ServerMonitor, dataset_factory: Callable[..., str]) -> None:
    test_model_explode(server, dataset_factory)
    server.call(
        VtkViewerView.viewer_prefix + VtkViewerView.viewer_schemas_dict["explode"]["rpc"],
        [{"viewer_id": "viewer_1", "ids": [model_id], "explode_factor": 0.0}],
    )
    assert server.compare_image("model/cube_side_view.jpeg")


def test_model_explode_blocks_color(
    server: ServerMonitor, dataset_factory: Callable[..., str]
) -> None:
    test_model_explode(server, dataset_factory)
    server.call(
        VtkModelBlocksView.model_blocks_prefix
        + VtkModelBlocksView.model_blocks_schemas_dict["visibility"]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "id": model_id,
                "block_ids": list(range(1, 48)),
                "visibility": False,
            }
        ],
    )
    server.call(
        VtkModelBlocksView.model_blocks_prefix
        + VtkModelBlocksView.model_blocks_schemas_dict["color"]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "id": model_id,
                "block_ids": [48],
                "color_mode": "constant",
                "color": {"red": 255, "green": 0, "blue": 0, "alpha": 1.0},
            }
        ],
    )
    assert server.compare_image("model/explode_blocks_color.jpeg")


def test_model_explode_then_shrink(
    server: ServerMonitor, dataset_factory: Callable[..., str]
) -> None:
    test_model_explode(server, dataset_factory)
    server.call(
        VtkViewerView.viewer_prefix + VtkViewerView.viewer_schemas_dict["shrink"]["rpc"],
        [{"viewer_id": "viewer_1", "ids": [model_id], "shrink_factor": 0.8}],
    )
    assert server.compare_image("model/explode_then_shrink.jpeg")


def test_model_explode_blocks_hidden(
    server: ServerMonitor, dataset_factory: Callable[..., str]
) -> None:
    test_model_explode(server, dataset_factory)
    server.call(
        VtkModelBlocksView.model_blocks_prefix
        + VtkModelBlocksView.model_blocks_schemas_dict["visibility"]["rpc"],
        [
            {
                "viewer_id": "viewer_1",
                "id": model_id,
                "block_ids": list(range(1, 49)),
                "visibility": False,
            }
        ],
    )
    assert server.compare_image("model/explode_blocks_hidden.jpeg")


def test_explode_stays_in_its_viewer(monkeypatch: pytest.MonkeyPatch) -> None:
    view = VtkModelView()
    view.coreServer = SharedObjects()
    monkeypatch.setattr(
        view,
        "get_viewer_data",
        lambda data_id: ViewerData(data_id, "stacked.vtm", "model", "polygons"),
    )
    source = vtkTrivialProducer()
    source.SetOutput(stacked_model())
    pipeline = VtkPipeline(source)  # type: ignore[arg-type]
    view.setup_pipeline(pipeline, "stacked")
    view.get_data_base()[model_id] = pipeline
    viewers = [Viewer.create(name, vtkWebApplication().GetObjectIdMap()) for name in ("a", "b")]
    for viewer in viewers:
        view.get_viewers()[viewer.viewer_id] = viewer
        view.add_object(viewer, model_id)

    view.set_explode(viewers[0], [model_id], 1.0)

    exploded, unexploded = (viewer.objects[model_id] for viewer in viewers)
    assert exploded.filters.explode_factor == 1.0
    assert exploded.actor.GetBounds()[5] > 10
    assert unexploded.filters.explode_factor == 0.0
    assert unexploded.actor.GetBounds() == pytest.approx((0, 30, 0, 10, 0, 10))
    # The exploded blocks are the ones of their viewer (flat index 2: the first leaf)
    assert exploded.filters.block_data_sets[2] is not unexploded.filters.block_data_sets[2]
