from __future__ import annotations

import json

import pytest

from dryv.api.contracts.api import CLIENT_CAPABILITIES_VERSION
from dryv.api.server.protocol.capabilities import parse_client_capabilities_text


def _payload() -> dict[str, object]:
    return {
        "version": CLIENT_CAPABILITIES_VERSION,
        "transport": {
            "resourceBundleZip": True,
            "artifactBundleZip": False,
            "websocket": True,
            "streaming": True,
        },
        "execution": {
            "workspace": {"read": True, "write": True, "virtual": False},
            "packs": {
                "local": True,
                "gitNative": True,
                "package": False,
                "githubProvider": False,
            },
            "authoring": {"backends": ["typescript", "python"]},
        },
    }


def test_parses_full_client_capabilities_and_normalizes_backends() -> None:
    parsed = parse_client_capabilities_text(json.dumps(_payload()))
    assert parsed.version == CLIENT_CAPABILITIES_VERSION
    assert parsed.transport.resource_bundle_zip is True
    assert parsed.execution.workspace.write is True
    assert parsed.execution.packs.git_native is True
    assert parsed.execution.authoring.backends == ("python", "typescript")


def test_rejects_unknown_client_capability_fields() -> None:
    payload = _payload()
    transport = payload["transport"]
    assert isinstance(transport, dict)
    transport["futureMagic"] = True
    with pytest.raises(ValueError, match="unknown fields"):
        parse_client_capabilities_text(json.dumps(payload))


def test_rejects_wrong_capability_version() -> None:
    payload = _payload()
    payload["version"] = "dryv.client/v999"
    with pytest.raises(ValueError, match="unsupported client capability version"):
        parse_client_capabilities_text(json.dumps(payload))


def test_rejects_non_boolean_capabilities() -> None:
    payload = _payload()
    execution = payload["execution"]
    assert isinstance(execution, dict)
    packs = execution["packs"]
    assert isinstance(packs, dict)
    packs["gitNative"] = "yes"
    with pytest.raises(ValueError, match="must be a boolean"):
        parse_client_capabilities_text(json.dumps(payload))
