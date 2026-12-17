from typing import TYPE_CHECKING

from opengeodeweb_viewer.rpc.model.surfaces.edges.model_surfaces_edges_protocols import (
    VtkModelSurfacesEdgesView,
)

if TYPE_CHECKING:
    from tests.conftest import ServerMonitor


# Local constants
model_id = "12345678901234567890123456789012"


def call_surfaces_edges(server: ServerMonitor, route: str, params: dict[str, object]) -> None:
    view = VtkModelSurfacesEdgesView
    server.call(
        view.model_surfaces_edges_prefix + view.model_surfaces_edges_schemas_dict[route]["rpc"],
        [{"viewer_id": "viewer_1", "id": model_id, **params}],
    )
