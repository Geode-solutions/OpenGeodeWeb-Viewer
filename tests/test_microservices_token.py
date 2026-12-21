import argparse
import asyncio
import logging
import secrets
from types import SimpleNamespace
from typing import TYPE_CHECKING

from wslink.protocol import AUTHENTICATION_ERROR  # type: ignore[import-untyped]

from opengeodeweb_viewer.app import (
    MICROSERVICES_AUTH_ENV,
    _Server,
    apply_microservices_token,
    redacted_args,
)
from opengeodeweb_viewer.rpc.viewer.viewer_protocols import VtkViewerView
from tests.helpers.server_env import server_env
from tests.helpers.wslink_hello import hello, replies

if TYPE_CHECKING:
    import pytest

WSLINK_DEFAULT_KEY = "wslink-secret"
TOKEN = secrets.token_urlsafe(32)
RESET_CAMERA = (
    VtkViewerView.viewer_prefix + VtkViewerView.viewer_schemas_dict["reset_camera"]["rpc"]
)


def validate(secret: str | None, token: object) -> bool:
    return asyncio.run(_Server.validateToken(SimpleNamespace(secret=secret), token, "c1"))


def test_auth_key_from_env() -> None:
    args = argparse.Namespace(authKey=WSLINK_DEFAULT_KEY)
    apply_microservices_token(args, {MICROSERVICES_AUTH_ENV: TOKEN})
    assert args.authKey == TOKEN


def test_auth_key_missing_env_warns(caplog: pytest.LogCaptureFixture) -> None:
    args = argparse.Namespace(authKey=WSLINK_DEFAULT_KEY)
    with caplog.at_level(logging.WARNING):
        apply_microservices_token(args, {MICROSERVICES_AUTH_ENV: ""})
    assert args.authKey == WSLINK_DEFAULT_KEY
    assert MICROSERVICES_AUTH_ENV in caplog.text


def test_redacted_args() -> None:
    args = argparse.Namespace(authKey=TOKEN, port="1234")
    redacted = redacted_args(args)
    assert TOKEN not in redacted
    assert "1234" in redacted
    assert args.authKey == TOKEN


def test_server_refuses_another_secret(token_server: str) -> None:
    response = hello(WSLINK_DEFAULT_KEY)
    assert "result" not in response
    assert token_server not in str(response)


def test_server_accepts_instance_token(token_server: str) -> None:
    response = hello(token_server)
    assert "clientID" in response["result"]


def test_unauthenticated_client_rpc_is_refused(token_server: str) -> None:
    hello_reply, rpc_reply = replies(WSLINK_DEFAULT_KEY, [RESET_CAMERA])
    assert "result" not in hello_reply
    assert "result" not in rpc_reply
    assert rpc_reply["error"]["code"] == AUTHENTICATION_ERROR
    assert token_server not in str(rpc_reply)


def test_validate_token_compares_with_secret() -> None:
    assert validate(TOKEN, TOKEN)
    assert not validate(TOKEN, WSLINK_DEFAULT_KEY)
    assert not validate(TOKEN, None)
    assert not validate(None, None)


def test_server_env_drops_shell_token(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(MICROSERVICES_AUTH_ENV, TOKEN)
    assert MICROSERVICES_AUTH_ENV not in server_env()
    assert server_env()["PYTHON_ENV"] == "test"
    assert server_env({MICROSERVICES_AUTH_ENV: "other"})[MICROSERVICES_AUTH_ENV] == "other"
