from typing import TYPE_CHECKING

from opengeodeweb_viewer.rpc.mesh.mesh_protocols import VtkMeshView
from opengeodeweb_viewer.rpc.viewer.viewer_protocols import VtkViewerView

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.conftest import ServerMonitor


grid_3d_id = "22345678901234567890123456789012"
slice_rpc = VtkViewerView.viewer_prefix + VtkViewerView.viewer_schemas_dict["slice"]["rpc"]


def register_grid_3d(server: ServerMonitor, dataset_factory: Callable[..., str]) -> None:
    dataset_factory(
        data_id=grid_3d_id,
        viewable_file="regular_grid_3d.vti",
        viewer_elements_type="cells",
    )
    server.create_data_viewer()
    server.call(
        VtkMeshView.mesh_prefix + VtkMeshView.mesh_schemas_dict["register"]["rpc"],
        [{"id": grid_3d_id, "name": "regular_grid_3d.vti"}],
    )
    server.add_to_viewer(grid_3d_id)
    assert server.compare_image("mesh/cells/slice_grid_3d_register.jpeg")


def call_slice(server: ServerMonitor, ids: list[str], slices: list[dict[str, int]]) -> object:
    server.call(slice_rpc, [{"viewer_id": "viewer_1", "ids": ids, "slices": slices}])
    return server.get_result(slice_rpc)
