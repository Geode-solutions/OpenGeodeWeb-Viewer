import importlib
import inspect
import pkgutil
from typing import Any

from opengeodeweb_viewer import rpc
from opengeodeweb_viewer.rpc.viewer import schemas
from opengeodeweb_viewer.typed_rpc import typed_rpc

PREFIX = "opengeodeweb_viewer."


def registered_rpcs() -> dict[str, Any]:
    rpcs: dict[str, Any] = {}
    for module_info in pkgutil.walk_packages(rpc.__path__, rpc.__name__ + "."):
        if not module_info.name.endswith("_protocols"):
            continue
        module = importlib.import_module(module_info.name)
        for _, cls in inspect.getmembers(module, inspect.isclass):
            for _, function in inspect.getmembers(cls, inspect.isfunction):
                for uri in getattr(function, "_wslinkuris", []):
                    rpcs[uri["uri"]] = function
    return rpcs


class StubProtocol:
    def __init__(self) -> None:
        self.published: list[tuple[str, object]] = []

    def publish(self, rpc_id: str, params: object) -> None:
        self.published.append((rpc_id, params))

    @typed_rpc(PREFIX, schemas.pick_colormap_route)
    def pick(self, _params: schemas.PickColormap) -> schemas.PickColormapResponse:
        return schemas.PickColormapResponse(data_id=None)

    @typed_rpc(PREFIX, schemas.get_point_position_route)
    def wrong_type(self, _params: schemas.GetPointPosition) -> schemas.GetPointPositionResponse:
        return schemas.PickColormapResponse()  # type: ignore[return-value]

    @typed_rpc(PREFIX, schemas.get_point_position_route)
    def invalid_payload(
        self, _params: schemas.GetPointPosition
    ) -> schemas.GetPointPositionResponse:
        return schemas.GetPointPositionResponse(x="a", y=0, z=0)  # type: ignore[arg-type]

    @typed_rpc(PREFIX, schemas.highlight_route)
    def highlight(self, _params: schemas.Highlight) -> schemas.HighlightResponse:
        return schemas.HighlightResponse(
            id="0" * 32,
            picked_id=0,
            field_type=schemas.highlight.PickedFieldType.POINT,
        )
