"""Typed declaration of capabilities offered by a Dryv client environment."""

from __future__ import annotations

from dataclasses import dataclass

CLIENT_CAPABILITIES_VERSION = "dryv.client/v1alpha1"


def _require_unique_text(values: tuple[str, ...], field: str) -> None:
    if len(set(values)) != len(values):
        raise ValueError(f"{field} must not contain duplicates")
    for value in values:
        if not value.strip():
            raise ValueError(f"{field} must not contain empty values")


@dataclass(frozen=True, slots=True)
class ClientTransportCapabilities:
    resource_bundle_zip: bool = False
    artifact_bundle_zip: bool = False
    websocket: bool = True
    streaming: bool = True


@dataclass(frozen=True, slots=True)
class ClientWorkspaceCapabilities:
    read: bool
    write: bool
    virtual: bool = False


@dataclass(frozen=True, slots=True)
class ClientPackCapabilities:
    local: bool = False
    git_native: bool = False
    package: bool = False
    github_provider: bool = False


@dataclass(frozen=True, slots=True)
class ClientAuthoringCapabilities:
    backends: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        _require_unique_text(self.backends, "authoring backends")
        if self.backends != tuple(sorted(self.backends)):
            raise ValueError("authoring backends must be sorted")


@dataclass(frozen=True, slots=True)
class ClientExecutionCapabilities:
    workspace: ClientWorkspaceCapabilities
    packs: ClientPackCapabilities
    authoring: ClientAuthoringCapabilities = ClientAuthoringCapabilities()


@dataclass(frozen=True, slots=True)
class ClientCapabilities:
    version: str
    transport: ClientTransportCapabilities
    execution: ClientExecutionCapabilities

    def __post_init__(self) -> None:
        if self.version != CLIENT_CAPABILITIES_VERSION:
            raise ValueError(f"unsupported client capability version: {self.version!r}")
