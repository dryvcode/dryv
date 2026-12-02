"""Strict parser for client capability declarations.

Raw JSON mappings are confined to this API boundary. Successful parsing returns
immutable typed client capability contracts.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence

from dryv_api.contracts.api.client import (
    CLIENT_CAPABILITIES_VERSION,
    ClientAuthoringCapabilities,
    ClientCapabilities,
    ClientExecutionCapabilities,
    ClientPackCapabilities,
    ClientTransportCapabilities,
    ClientWorkspaceCapabilities,
)


def _object(value: object, field: str) -> Mapping[str, object]:
    if not isinstance(value, Mapping):
        raise ValueError(f"{field} must be an object")
    for key in value:
        if not isinstance(key, str):
            raise ValueError(f"{field} keys must be strings")
    return value


def _boolean(value: object, field: str) -> bool:
    if not isinstance(value, bool):
        raise ValueError(f"{field} must be a boolean")
    return value


def _string(value: object, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a non-empty string")
    return value


def _strings(value: object, field: str) -> tuple[str, ...]:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes, bytearray)):
        raise ValueError(f"{field} must be an array")
    values = tuple(_string(item, f"{field}[]") for item in value)
    if len(set(values)) != len(values):
        raise ValueError(f"{field} must not contain duplicates")
    return tuple(sorted(values))


def _only_fields(data: Mapping[str, object], field: str, expected: set[str]) -> None:
    keys = set(data)
    missing = expected - keys
    if missing:
        raise ValueError(f"{field} is missing required fields: {', '.join(sorted(missing))}")
    unknown = keys - expected
    if unknown:
        raise ValueError(f"{field} has unknown fields: {', '.join(sorted(unknown))}")


def parse_client_capabilities_text(raw: str) -> ClientCapabilities:
    try:
        value: object = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError("client capabilities must be valid JSON") from exc
    return parse_client_capabilities(value)


def parse_client_capabilities(value: object) -> ClientCapabilities:
    root = _object(value, "client capabilities")
    _only_fields(root, "client capabilities", {"version", "transport", "execution"})
    version = _string(root["version"], "version")
    if version != CLIENT_CAPABILITIES_VERSION:
        raise ValueError(
            f"unsupported client capability version {version!r}; expected {CLIENT_CAPABILITIES_VERSION!r}"
        )

    transport = _object(root["transport"], "transport")
    _only_fields(
        transport,
        "transport",
        {"resourceBundleZip", "artifactBundleZip", "websocket", "streaming"},
    )

    execution = _object(root["execution"], "execution")
    _only_fields(execution, "execution", {"workspace", "packs", "authoring"})

    workspace = _object(execution["workspace"], "execution.workspace")
    _only_fields(workspace, "execution.workspace", {"read", "write", "virtual"})

    packs = _object(execution["packs"], "execution.packs")
    _only_fields(
        packs,
        "execution.packs",
        {"local", "gitNative", "package", "githubProvider"},
    )

    authoring = _object(execution["authoring"], "execution.authoring")
    _only_fields(authoring, "execution.authoring", {"backends"})

    return ClientCapabilities(
        version=version,
        transport=ClientTransportCapabilities(
            resource_bundle_zip=_boolean(
                transport["resourceBundleZip"], "transport.resourceBundleZip"
            ),
            artifact_bundle_zip=_boolean(
                transport["artifactBundleZip"], "transport.artifactBundleZip"
            ),
            websocket=_boolean(transport["websocket"], "transport.websocket"),
            streaming=_boolean(transport["streaming"], "transport.streaming"),
        ),
        execution=ClientExecutionCapabilities(
            workspace=ClientWorkspaceCapabilities(
                read=_boolean(workspace["read"], "execution.workspace.read"),
                write=_boolean(workspace["write"], "execution.workspace.write"),
                virtual=_boolean(workspace["virtual"], "execution.workspace.virtual"),
            ),
            packs=ClientPackCapabilities(
                local=_boolean(packs["local"], "execution.packs.local"),
                git_native=_boolean(packs["gitNative"], "execution.packs.gitNative"),
                package=_boolean(packs["package"], "execution.packs.package"),
                github_provider=_boolean(packs["githubProvider"], "execution.packs.githubProvider"),
            ),
            authoring=ClientAuthoringCapabilities(
                backends=_strings(authoring["backends"], "execution.authoring.backends")
            ),
        ),
    )
