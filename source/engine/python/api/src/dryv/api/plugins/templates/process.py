"""The environment and errors of template-server processes the Engine starts."""

from __future__ import annotations

import os


class TemplateServerLaunchError(RuntimeError):
    pass


def _template_server_environment() -> dict[str, str]:
    """Return an isolated child environment for a template-server project."""

    environment = os.environ.copy()
    environment.pop("VIRTUAL_ENV", None)
    return environment
