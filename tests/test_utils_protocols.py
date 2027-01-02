import gc
from typing import TYPE_CHECKING
from unittest.mock import Mock

from opengeodeweb_microservice.database import connection
from opengeodeweb_microservice.database.connection import get_session
from opengeodeweb_microservice.database.data import Data
from vtkmodules.vtkWebCore import vtkWebApplication

from opengeodeweb_viewer.image_delivery import ViewerImageDelivery
from opengeodeweb_viewer.rpc.mesh.mesh_protocols import VtkMeshView
from opengeodeweb_viewer.rpc.utils_protocols import VtkUtilsView
from opengeodeweb_viewer.rpc.viewer.viewer_protocols import VtkViewerView
from opengeodeweb_viewer.viewer import Viewer
from tests.basemap_opacity_helpers import add_detail, add_viewer, draw, relief_view
from tests.mesh.mesh_helpers import apply_basemap
from tests.utils_protocols_helpers import (
    LATE_CALLS,
    LATE_DATA_CALLS,
    add_previews,
    call_rpc,
    follow_data,
    is_missing_data,
    prop_classes,
)

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    import pytest

    from tests.conftest import ServerMonitor


def test_reset_project_after_import(
    server: ServerMonitor, dataset_factory: Callable[..., str]
) -> None:
    # Mock
    pre_id = "00000000000000000000000123456789"
    dataset_factory(data_id=pre_id, viewable_file="hat.vtp", viewer_elements_type="polygons")
    server.create_data_viewer()
    server.call(
        VtkMeshView.mesh_prefix + VtkMeshView.mesh_schemas_dict["register"]["rpc"],
        [{"id": pre_id, "name": "hat.vtp"}],
    )
    server.add_to_viewer(pre_id)
    assert server.compare_image("mesh/register.jpeg") is True

    # Import
    with get_session() as session:
        session.query(Data).delete()
        session.commit()

    post_id = "00000000000000000000000987654321"
    dataset_factory(data_id=post_id, viewable_file="hat.vtp", viewer_elements_type="polygons")

    server.call(
        VtkUtilsView.utils_prefix + VtkUtilsView.utils_schemas_dict["import_project"]["rpc"]
    )
    server.get_result(
        VtkUtilsView.utils_prefix + VtkUtilsView.utils_schemas_dict["import_project"]["rpc"]
    )

    # The import disposed of the viewers: the client creates them again
    server.create_viewer()
    assert server.compare_image("viewer/create_viewer.jpeg") is True

    server.call(
        VtkMeshView.mesh_prefix + VtkMeshView.mesh_schemas_dict["register"]["rpc"],
        [{"id": post_id, "name": "hat.vtp"}],
    )
    server.add_to_viewer(post_id)
    assert server.compare_image("viewer/import_project.jpeg") is True


def test_a_project_opens_in_place_of_one_with_a_map(
    server: ServerMonitor, dataset_factory: Callable[..., str]
) -> None:
    former_id = apply_basemap(server, dataset_factory)
    view_id = server.view_ids["viewer_1"]
    utils, viewer = VtkUtilsView.utils_prefix, VtkViewerView.viewer_prefix

    # The calls of the front, in its order: it releases the open project while its viewer_1 is
    # still shown, closes it, then creates a first new one...
    for rpc, params in (
        (utils + "release_database", [{}]),
        ("viewport.image.push.original.size", [view_id, 400, 300]),
        (viewer + "render", [{"viewer_id": "viewer_1"}]),
        ("viewport.image.push.observer.remove", [view_id]),
        (viewer + "render", [{"viewer_id": "viewer_1"}]),
        (viewer + "reset_viewers", [{}]),
        (viewer + "create_viewer", [{"viewer_id": "viewer_1"}]),
    ):
        response = call_rpc(server, rpc, params)
        assert "error" not in response, (rpc, response)
        assert "error" not in response["result"], (rpc, response)
    # ...where nothing of it is left
    response = call_rpc(
        server, viewer + "add_to_viewer", [{"viewer_id": "viewer_1", "id": former_id}]
    )
    assert is_missing_data(response, former_id), response

    # ...then loads the new one in another viewer_1
    with get_session() as session:
        session.query(Data).delete()
        session.commit()
    opened_id = "00000000000000000000000987654321"
    dataset_factory(data_id=opened_id, viewable_file="hat.vtp", viewer_elements_type="polygons")
    server.call(utils + "import_project", [{}])
    assert "error" not in server.get_rpc_response(utils + "import_project")
    server.create_viewer()
    register = VtkMeshView.mesh_prefix + VtkMeshView.mesh_schemas_dict["register"]["rpc"]
    server.call(register, [{"id": opened_id, "name": "hat.vtp"}])
    server.add_to_viewer(opened_id)
    assert server.compare_image("viewer/import_project.jpeg")


def test_late_calls_on_a_released_project(
    server: ServerMonitor, dataset_factory: Callable[..., str]
) -> None:
    former_id = apply_basemap(server, dataset_factory)
    unknown_id = "0000000000000000000000000unknown"
    release = VtkUtilsView.utils_prefix + "release_database"
    viewer = VtkViewerView.viewer_prefix
    call_rpc(server, viewer + "grid_scale", [{"viewer_id": "viewer_1", "visibility": True}])
    # Released twice, like by a front that tries again
    for _ in range(2):
        response = call_rpc(server, release, [{}])
        assert "error" not in response, response

    for rpc, params in LATE_CALLS.items():
        response = call_rpc(server, viewer + rpc, [{"viewer_id": "viewer_1", **params}])
        assert "error" not in response, (rpc, response)
    # A call that names a data of the project gets the answer of any unknown data
    for rpc, params in LATE_DATA_CALLS.items():
        former, unknown = (
            call_rpc(server, viewer + rpc, [{"viewer_id": "viewer_1", **params, "ids": [data_id]}])
            for data_id in (former_id, unknown_id)
        )
        assert str(former).replace(former_id, unknown_id) == str(unknown)
        assert is_missing_data(former, former_id), (rpc, former)


def test_releasing_a_project_frees_its_data_and_keeps_the_empty_viewers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The database of the tests stays open
    monkeypatch.setattr(connection, "close_database", Mock())
    view, viewer = relief_view(tmp_path)
    add_detail(view, tmp_path)
    viewers = [viewer, add_viewer(view, "viewer_2")]
    for shown in viewers:
        add_previews(shown)
        draw(view, shown)
    freed: list[str] = []
    followed = follow_data(view, freed)
    utils = VtkUtilsView()
    utils.coreServer = view.coreServer
    utils.coreServer.setSharedObject("publisher", ViewerImageDelivery())

    utils.release_database({})
    gc.collect()

    assert sorted(freed) == sorted(followed)
    assert view.get_data_base() == {}
    assert list(view.get_viewers().values()) == viewers
    fresh = Viewer.create("fresh", vtkWebApplication().GetObjectIdMap())
    fresh.widget.EnabledOff()
    for shown in viewers:
        assert shown.objects == {}
        assert prop_classes(shown) == prop_classes(fresh)
        assert not draw(view, shown).any()


def test_viewer_style_after_import(server: ServerMonitor) -> None:
    server.create_viewer()
    server.call(
        VtkUtilsView.utils_prefix + VtkUtilsView.utils_schemas_dict["import_project"]["rpc"]
    )
    server.get_result(
        VtkUtilsView.utils_prefix + VtkUtilsView.utils_schemas_dict["import_project"]["rpc"]
    )
    server.create_viewer()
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
    assert server.compare_image("viewer/orientation_widget_compass.jpeg") is True


def test_rendering_warnings(server: ServerMonitor) -> None:
    rpc = VtkUtilsView.utils_prefix + VtkUtilsView.utils_schemas_dict["rendering_warnings"]["rpc"]
    server.call(rpc)
    assert server.get_result(rpc) == {"warnings": []}
