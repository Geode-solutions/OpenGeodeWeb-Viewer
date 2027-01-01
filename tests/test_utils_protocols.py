from typing import TYPE_CHECKING

from opengeodeweb_microservice.database.connection import get_session
from opengeodeweb_microservice.database.data import Data

from opengeodeweb_viewer.rpc.mesh.mesh_protocols import VtkMeshView
from opengeodeweb_viewer.rpc.utils_protocols import VtkUtilsView
from opengeodeweb_viewer.rpc.viewer.viewer_protocols import VtkViewerView
from tests.mesh.mesh_helpers import apply_basemap

if TYPE_CHECKING:
    from collections.abc import Callable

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
    utils, viewer = VtkUtilsView.utils_prefix, VtkViewerView.viewer_prefix

    # The calls of the front, in its order: it empties the open project in a first viewer_1...
    for rpc in (utils + "release_database", viewer + "reset_viewers"):
        server.call(rpc, [{}])
        assert "error" not in server.get_rpc_response(rpc)
    create_viewer = viewer + "create_viewer"
    server.call(create_viewer, [{"viewer_id": "viewer_1"}])
    response = server.get_rpc_response(create_viewer)
    assert "error" not in response, response
    # ...where nothing of it is left
    add_to_viewer = viewer + "add_to_viewer"
    server.call(add_to_viewer, [{"viewer_id": "viewer_1", "id": former_id}])
    assert "error" in server.get_rpc_response(add_to_viewer)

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
