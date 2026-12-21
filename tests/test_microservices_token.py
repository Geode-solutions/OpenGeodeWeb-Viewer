import argparse
import logging
import secrets
from typing import TYPE_CHECKING

from opengeodeweb_viewer.app import (
    MICROSERVICES_TOKEN_ENV,
    apply_microservices_token,
    redacted_args,
)
from tests.helpers.wslink_hello import hello

if TYPE_CHECKING:
    import pytest

WSLINK_DEFAULT_KEY = "wslink-secret"
TOKEN = secrets.token_urlsafe(32)


def test_auth_key_from_env() -> None:
    args = argparse.Namespace(authKey=WSLINK_DEFAULT_KEY)
    apply_microservices_token(args, {MICROSERVICES_TOKEN_ENV: TOKEN})
    assert args.authKey == TOKEN


def test_auth_key_missing_env_warns(caplog: pytest.LogCaptureFixture) -> None:
    args = argparse.Namespace(authKey=WSLINK_DEFAULT_KEY)
    with caplog.at_level(logging.WARNING):
        apply_microservices_token(args, {MICROSERVICES_TOKEN_ENV: ""})
    assert args.authKey == WSLINK_DEFAULT_KEY
    assert MICROSERVICES_TOKEN_ENV in caplog.text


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
