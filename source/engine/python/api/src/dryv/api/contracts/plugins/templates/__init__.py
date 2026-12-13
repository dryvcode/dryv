"""Shared typed contracts for every Dryv template server."""

from .render import (
    FileChunk,
    FileCompleted,
    FileDiagnostic,
    FileFailed,
    FileStarted,
    RenderFileRequest,
    TemplateRenderEvent,
)
from .server import (
    SERVER_API_VERSION,
    TEMPLATE_PROTOCOL_VERSION,
    RuntimeKind,
    ServerDescriptor,
    ServerInfo,
    ServerKind,
    ServerRegistry,
)
from .session import (
    SessionAttach,
    SessionAttached,
    SessionClose,
    SessionClosed,
    SessionOpenRequest,
    SessionOpenResponse,
)
from .template import TemplatePut, TemplateReady

__all__ = [
    "SERVER_API_VERSION",
    "TEMPLATE_PROTOCOL_VERSION",
    "FileChunk",
    "FileCompleted",
    "FileDiagnostic",
    "FileFailed",
    "FileStarted",
    "RenderFileRequest",
    "RuntimeKind",
    "ServerDescriptor",
    "ServerInfo",
    "ServerKind",
    "ServerRegistry",
    "SessionAttach",
    "SessionAttached",
    "SessionClose",
    "SessionClosed",
    "SessionOpenRequest",
    "SessionOpenResponse",
    "TemplatePut",
    "TemplateReady",
    "TemplateRenderEvent",
]
