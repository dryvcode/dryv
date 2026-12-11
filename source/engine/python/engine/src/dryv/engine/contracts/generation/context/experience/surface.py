from __future__ import annotations

from typing import Literal

from dryv.engine.contracts.generation.context.common import (
    GroupedSemanticContext,
    SemanticLinkContext,
)


class SurfaceContext(GroupedSemanticContext):
    kind: Literal["web", "mobile", "desktop", "cli", "embedded"]
    views: list[SemanticLinkContext]
    applications: list[SemanticLinkContext]
