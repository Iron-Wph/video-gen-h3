from __future__ import annotations

import ast
import importlib.util
import json
import sys
import uuid
from pathlib import Path

import pytest


@pytest.fixture(scope="module")
def credentials_module():
    path = Path(__file__).resolve().parents[2] / "credentials.py"
    spec = importlib.util.spec_from_file_location("minimax_h3_credentials_for_tests", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_environment_credentials_override_ui_inputs(credentials_module):
    marker = "env-" + "credential-" + str(uuid.uuid4())
    resolved = credentials_module.resolve_credentials(
        "https://ui.invalid/api",
        "ui-value",
        environ={
            credentials_module.ENV_BASE_URL: "https://metaso.cn/api/minimax/",
            credentials_module.ENV_TOKEN: marker,
        },
    )

    assert resolved.base_url == "https://metaso.cn/api/minimax"
    assert resolved.token == marker
    assert marker not in repr(resolved)


def test_ui_inputs_remain_compatible_without_environment(credentials_module):
    resolved = credentials_module.resolve_credentials(
        "https://api.minimaxi.com/",
        "ui-value",
        environ={},
    )

    assert resolved.base_url == "https://api.minimaxi.com"
    assert resolved.token == "ui-value"


def test_health_payload_exposes_no_token_characteristics(credentials_module):
    marker = "health-" + "credential-" + str(uuid.uuid4())
    payload = credentials_module.credential_health(
        {
            credentials_module.ENV_BASE_URL: "https://metaso.cn/api/minimax",
            credentials_module.ENV_TOKEN: marker,
        }
    )
    serialized = json.dumps(payload, sort_keys=True)

    assert payload == {"configured": True, "base_url_origin": "https://metaso.cn"}
    assert marker not in serialized
    assert set(payload) == {"configured", "base_url_origin"}


def test_health_is_not_configured_without_process_token(credentials_module):
    assert credentials_module.credential_health({}) == {
        "configured": False,
        "base_url_origin": "https://metaso.cn",
    }


@pytest.mark.parametrize("base_url", ["metaso.cn/api", "file:///tmp/secret"])
def test_invalid_base_url_raises_redacted_error(credentials_module, base_url):
    marker = "bad-" + "credential-" + str(uuid.uuid4())

    with pytest.raises(credentials_module.CredentialConfigurationError) as raised:
        credentials_module.resolve_credentials(base_url, marker, environ={})

    assert marker not in str(raised.value)


def test_key_node_resolves_credentials_before_constructing_key():
    nodes_path = Path(__file__).resolve().parents[2] / "nodes.py"
    tree = ast.parse(nodes_path.read_text(encoding="utf-8"))
    key_node = next(
        node
        for node in tree.body
        if isinstance(node, ast.ClassDef) and node.name == "MiniMaxH3KeyNode"
    )
    execute = next(
        node
        for node in key_node.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == "execute"
    )
    called_names = {
        node.func.id
        for node in ast.walk(execute)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
    }

    assert {"resolve_credentials", "MinimaxH3Key"} <= called_names


def test_health_route_is_registered_and_uses_safe_health_payload():
    routes_path = Path(__file__).resolve().parents[2] / "routes.py"
    source = routes_path.read_text(encoding="utf-8")

    assert 'routes.get("/minimax_h3/health")' in source
    assert "credential_health()" in source
    assert "MINIMAX_H3_TOKEN" not in source
