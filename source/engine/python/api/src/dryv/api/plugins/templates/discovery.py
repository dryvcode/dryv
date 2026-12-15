"""Load a server bootstrap file and discover its typed runtime contract."""

from __future__ import annotations

from pathlib import Path

import httpx
import yaml

from dryv.api.contracts.plugins.templates import (
    TEMPLATE_PROTOCOL_VERSION,
    ServerDescriptor,
    ServerInfo,
    ServerKind,
)

from .parsers import parse_server_document, parse_server_info


class TemplateServerDiscoveryError(RuntimeError):
    pass


class TemplateServerUnavailableError(TemplateServerDiscoveryError):
    pass


def load_server_descriptors(path: str | Path) -> tuple[ServerDescriptor, ...]:
    source = Path(path)
    raw: object = yaml.safe_load(source.read_text(encoding="utf-8"))
    try:
        document = parse_server_document(raw)
    except ValueError as exc:
        hint = "if an earlier setup wrote this file, run setup again"
        raise ValueError(f"invalid {source}: {exc}; {hint}") from exc
    return document.servers


async def discover_server(
    descriptor: ServerDescriptor,
    *,
    http: httpx.AsyncClient,
) -> ServerInfo:
    if descriptor.url is None:
        raise TemplateServerDiscoveryError(f"template server {descriptor.name!r} has no url")
    try:
        response = await http.get(descriptor.url)
    except httpx.RequestError as exc:
        raise TemplateServerUnavailableError(
            f"could not reach template server {descriptor.name!r}: {exc}"
        ) from exc

    try:
        response.raise_for_status()
        payload: object = response.json()
        info = parse_server_info(payload)
    except (httpx.HTTPStatusError, ValueError) as exc:
        raise TemplateServerDiscoveryError(
            f"could not discover template server {descriptor.name!r}: {exc}"
        ) from exc

    if (
        descriptor.kind is not ServerKind.TEMPLATE_SERVER
        or info.kind is not ServerKind.TEMPLATE_SERVER
    ):
        raise TemplateServerDiscoveryError("server is not a TEMPLATE_SERVER")
    if info.protocol_version != TEMPLATE_PROTOCOL_VERSION:
        raise TemplateServerDiscoveryError(
            f"unsupported template protocol {info.protocol_version!r}; "
            f"expected {TEMPLATE_PROTOCOL_VERSION!r}"
        )
    if not info.ready:
        raise TemplateServerDiscoveryError(f"template server {descriptor.name!r} is not ready")

    return info
