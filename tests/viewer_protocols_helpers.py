from typing import TYPE_CHECKING

from opengeodeweb_viewer.rpc.viewer.viewer_protocols import VtkViewerView

if TYPE_CHECKING:
    from tests.conftest import ServerMonitor


def png_size(blob: bytes) -> tuple[int, int]:
    return int.from_bytes(blob[16:20], "big"), int.from_bytes(blob[20:24], "big")


def take_sized_screenshot(server: ServerMonitor, **size: int) -> bytes:
    rpc = VtkViewerView.viewer_prefix + VtkViewerView.viewer_schemas_dict["take_screenshot"]["rpc"]
    server.call(
        rpc,
        [
            {
                "viewer_id": "viewer_1",
                "filename": "take_screenshot_size",
                "output_extension": "png",
                "include_background": True,
                **size,
            }
        ],
    )
    blob = server.get_result(rpc)["blob"]
    assert type(blob) is bytes
    return blob
