from typing import TYPE_CHECKING, Any

import msgpack  # type: ignore[import-untyped]
from websocket import WebSocket, create_connection
from wslink.chunking import UnChunker, generate_chunks  # type: ignore[import-untyped]

from opengeodeweb_viewer.config import TestConfig

if TYPE_CHECKING:
    from collections.abc import Sequence


def _send(ws: WebSocket, message: dict[str, Any]) -> None:
    for chunk in generate_chunks(msgpack.packb(message), 0):
        ws.send_binary(chunk)


def _receive(ws: WebSocket, unchunker: UnChunker) -> dict[str, Any]:
    while True:
        response: dict[str, Any] | None = unchunker.process_chunk(ws.recv())
        if response is not None:
            return response


def replies(secret: str, methods: Sequence[str] = ()) -> list[dict[str, Any]]:
    """Replies of the test server to a new client authenticating with this secret, then calling
    each method on the same connection."""
    ws = create_connection(f"ws://localhost:{TestConfig.PORT}/ws")
    try:
        unchunker = UnChunker()
        _send(ws, {"id": "system:hello", "method": "wslink.hello", "args": [{"secret": secret}]})
        result = [_receive(ws, unchunker)]
        for method in methods:
            _send(ws, {"id": f"rpc:{method}", "method": method, "args": [{}]})
            result.append(_receive(ws, unchunker))
        return result
    finally:
        ws.close()


def hello(secret: str) -> dict[str, Any]:
    """Reply of the test server to a new client authenticating with this secret."""
    return replies(secret)[0]
