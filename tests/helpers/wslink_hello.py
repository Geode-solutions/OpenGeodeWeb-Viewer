from typing import Any

import msgpack  # type: ignore[import-untyped]
from websocket import create_connection
from wslink.chunking import UnChunker, generate_chunks  # type: ignore[import-untyped]

from opengeodeweb_viewer.config import TestConfig


def hello(secret: str) -> dict[str, Any]:
    """Reply of the test server to a new client authenticating with this secret."""
    ws = create_connection(f"ws://localhost:{TestConfig.PORT}/ws")
    try:
        message = {"id": "system:hello", "method": "wslink.hello", "args": [{"secret": secret}]}
        for chunk in generate_chunks(msgpack.packb(message), 0):
            ws.send_binary(chunk)
        unchunker = UnChunker()
        while True:
            response: dict[str, Any] | None = unchunker.process_chunk(ws.recv())
            if response is not None:
                return response
    finally:
        ws.close()
