from __future__ import annotations

import hashlib
import json
from typing import Literal, Self

from pydantic import Field, JsonValue, RootModel, field_validator, model_validator

from dryv.engine.contracts.semantic.common import ContractModel
from dryv.engine.work_counters import DIGEST_COMPUTE, count


def digest_text(content: str) -> str:
    count(DIGEST_COMPUTE)
    return "sha256:" + hashlib.sha256(content.encode("utf-8")).hexdigest()


class TemplateSourceSpan(ContractModel):
    source: str = Field(min_length=1)
    line: int = Field(default=1, ge=1)
    column: int = Field(default=1, ge=1)


class TemplateDiagnostic(ContractModel):
    code: str
    message: str
    severity: Literal["error", "warning", "info"] = "error"
    span: TemplateSourceSpan | None = None
    path: str | None = None


class RendererProvider(ContractModel):
    name: str = Field(min_length=1)
    version: str = Field(min_length=1)
    analysis: bool = True
    strict: bool = True
    hermetic: bool = True
    helpers_version: str = "builtin-v1"


class RendererConfiguration(ContractModel):
    """Finite syntax/output settings; strict generation cannot be disabled."""

    no_escape: bool = False
    autoescape: bool = False
    trim_blocks: bool = False
    lstrip_blocks: bool = False
    keep_trailing_newline: bool = False
    output_escape: Literal["none", "escape", "json"] = "none"


class TemplateResource(ContractModel):
    source: str = Field(min_length=1)
    content: str
    digest: str

    @model_validator(mode="after")
    def validate_resource(self) -> Self:
        if (
            self.source.startswith("/")
            or "\\" in self.source
            or any(part in {"", ".", ".."} for part in self.source.split("/"))
        ):
            raise ValueError("template resource must have a safe relative source path")
        if self.digest != digest_text(self.content):
            raise ValueError("template resource digest mismatch")
        return self

    @classmethod
    def create(cls, source: str, content: str) -> TemplateResource:
        return cls(source=source, content=content, digest=digest_text(content))


class AnalysisIdentity(ContractModel):
    digest: str = Field(pattern=r"^sha256:[a-f0-9]{64}$")


_IDENTITY_LIMIT = 4096
_IDENTITIES: dict[int, tuple[TemplateSnapshot, AnalysisIdentity]] = {}


class TemplateSnapshot(ContractModel):
    version: Literal["dryv.templates/v1alpha1"] = "dryv.templates/v1alpha1"
    vocabulary: Literal["dryv.context/v1alpha1"] = "dryv.context/v1alpha1"
    provider: RendererProvider
    configuration: RendererConfiguration = RendererConfiguration()
    root: str
    resources: tuple[TemplateResource, ...]

    @model_validator(mode="after")
    def validate_snapshot(self) -> Self:
        sources = tuple(item.source for item in self.resources)
        if sources != tuple(sorted(set(sources))):
            raise ValueError("snapshot resources must be unique and sorted by source")
        if self.root not in sources:
            raise ValueError("snapshot root is not supplied")
        return self

    @property
    def identity(self) -> AnalysisIdentity:
        # Hash only the transport representation, never semantic/planning models. A snapshot is frozen, so
        # its digest is kept per object (an object-keyed table, because private model attributes would take
        # part in equality). The table holds the snapshots, so an id is never reused while it is listed.
        cached = _IDENTITIES.get(id(self))
        if cached is not None and cached[0] is self:
            return cached[1]
        wire = json.dumps(
            self.model_dump(mode="json"),
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        )
        identity = AnalysisIdentity(digest=digest_text(wire))
        if len(_IDENTITIES) >= _IDENTITY_LIMIT:
            _IDENTITIES.clear()
        _IDENTITIES[id(self)] = (self, identity)
        return identity

    def __hash__(self) -> int:
        return hash(self.model_dump_json())


class ExactContextRequirement(ContractModel):
    path: str = Field(min_length=1)


class SubtreeContextRequirement(ContractModel):
    path: str = Field(min_length=1)
    reason: str = Field(min_length=1)


class ContextRequirementSet(ContractModel):
    version: Literal["dryv.context-requirements/v1alpha1"] = "dryv.context-requirements/v1alpha1"
    exact: tuple[ExactContextRequirement, ...] = ()
    subtree: tuple[SubtreeContextRequirement, ...] = ()

    @model_validator(mode="after")
    def canonical_order(self) -> Self:
        for paths in (tuple(r.path for r in self.exact), tuple(r.path for r in self.subtree)):
            if paths != tuple(sorted(set(paths))):
                raise ValueError("requirements must be deduplicated and sorted")
        return self


class TemplateDependency(ContractModel):
    source: str
    digest: str


class TemplateAnalysisRequest(ContractModel):
    snapshot: TemplateSnapshot


class TemplateAnalysisResult(ContractModel):
    version: Literal["dryv.templates/v1alpha1"] = "dryv.templates/v1alpha1"
    identity: AnalysisIdentity
    requirements: ContextRequirementSet
    dependencies: tuple[TemplateDependency, ...] = ()
    diagnostics: tuple[TemplateDiagnostic, ...] = ()


class RendererContext(RootModel[dict[str, JsonValue]]):
    """JSON object exclusively at the final renderer transport boundary."""

    @field_validator("root")
    @classmethod
    def finite_json(cls, value: dict[str, JsonValue]) -> dict[str, JsonValue]:
        json.dumps(value, allow_nan=False)
        return value


class TemplateRenderRequest(ContractModel):
    request_id: str
    snapshot: TemplateSnapshot
    identity: AnalysisIdentity
    context: RendererContext

    @model_validator(mode="after")
    def same_snapshot(self) -> Self:
        if self.identity != self.snapshot.identity:
            raise ValueError("render snapshot differs from analysis identity; re-analyze")
        return self


class TemplateRenderResult(ContractModel):
    request_id: str
    identity: AnalysisIdentity
    content: str
