# Standard library imports
import json
from typing import TYPE_CHECKING

# Third party imports
import fastjsonschema  # type: ignore[import-untyped]
import pytest

# Local application imports
from opengeodeweb_viewer.typed_rpc import TYPED_RPC_MARKER
from opengeodeweb_viewer.utils_functions import _params_validator, validate_schema
from tests.typed_rpcs_helpers import PREFIX, StubProtocol, registered_rpcs

if TYPE_CHECKING:
    from opengeodeweb_microservice.schemas import SchemaDict


def test_every_rpc_is_typed() -> None:
    rpcs = {uri: f for uri, f in registered_rpcs().items() if uri.startswith(PREFIX)}
    assert rpcs
    for uri, function in rpcs.items():
        assert getattr(function, TYPED_RPC_MARKER, False), (
            f"{uri} must be registered with @typed_rpc"
        )


def test_typed_rpc_returns_dict_without_none() -> None:
    assert StubProtocol().pick({"viewer_id": "viewer_1", "x": 1, "y": 2}) == {}


def test_typed_rpc_returns_json_serializable_enum() -> None:
    payload = StubProtocol().highlight(
        {"viewer_id": "viewer_1", "field_type": "POINT", "ids": ["0" * 32], "x": 1, "y": 2}
    )
    assert payload["field_type"] == "POINT"
    json.dumps(payload)


def test_typed_rpc_stream_publishes() -> None:
    protocol = StubProtocol()
    protocol.pick({"viewer_id": "viewer_1", "x": 1, "y": 2}, stream=True)
    assert protocol.published == [
        (PREFIX + "pick_colormap", {"viewer_id": "viewer_1", "x": 1, "y": 2})
    ]


def test_typed_rpc_bad_params() -> None:
    with pytest.raises(Exception, match="Bad request"):
        StubProtocol().pick({"viewer_id": "viewer_1", "x": "not a number", "y": 2})


def test_typed_rpc_wrong_response_type() -> None:
    with pytest.raises(TypeError):
        StubProtocol().wrong_type({"viewer_id": "viewer_1", "x": 1, "y": 2})


def test_typed_rpc_invalid_response(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PYTHON_ENV", "test")
    with pytest.raises(fastjsonschema.JsonSchemaException):
        StubProtocol().invalid_payload({"viewer_id": "viewer_1", "x": 1, "y": 2})


def test_validate_schema_compiles_once(monkeypatch: pytest.MonkeyPatch) -> None:
    compiled: list[object] = []
    compile_schema = fastjsonschema.compile

    def counting_compile(schema: dict[str, object]) -> object:
        compiled.append(schema)
        return compile_schema(schema)

    monkeypatch.setattr(fastjsonschema, "compile", counting_compile)
    schema: SchemaDict = {
        "$id": "compiles_once",
        "rpc": "compiles_once",
        "type": "object",
        "properties": {"name": {"type": "string"}},
        "required": ["name"],
    }
    validate_schema({"name": "value"}, schema)
    with pytest.raises(ValueError, match="Bad request"):
        validate_schema({}, schema)
    assert len(compiled) == 1


def test_validate_schema_does_not_cache_by_id_field() -> None:
    first: SchemaDict = {"$id": "shared", "rpc": "shared", "type": "object", "required": ["a"]}
    second: SchemaDict = {"$id": "shared", "rpc": "shared", "type": "object", "required": ["b"]}
    validate_schema({"a": "value"}, first)
    validate_schema({"b": "value"}, second)
    with pytest.raises(ValueError, match="Bad request"):
        validate_schema({"b": "value"}, first)
    with pytest.raises(ValueError, match="Bad request"):
        validate_schema({"a": "value"}, second)


def test_malformed_schema_fails_on_every_call() -> None:
    schema: SchemaDict = {"$id": "malformed", "rpc": "malformed", "type": "not a type"}
    for _ in range(2):
        with pytest.raises(fastjsonschema.JsonSchemaDefinitionException):
            _params_validator(schema)
