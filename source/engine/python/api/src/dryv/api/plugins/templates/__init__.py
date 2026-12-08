"""Discovery and typed connection helpers for template servers."""

from .client import TemplateServerClient
from .discovery import (
    TemplateServerDiscoveryError,
    TemplateServerUnavailableError,
    discover_server,
    load_server_descriptors,
)
from .parsers import parse_json_object
from .process import TemplateServerLaunchError
from .session import TemplateProtocolError, TemplateSession

__all__ = [
    "TemplateProtocolError",
    "TemplateServerClient",
    "TemplateServerDiscoveryError",
    "TemplateServerLaunchError",
    "TemplateServerUnavailableError",
    "TemplateSession",
    "discover_server",
    "load_server_descriptors",
    "parse_json_object",
]
