from __future__ import annotations

from typing import Annotated, ClassVar, Literal, TypeAlias

from pydantic import Field, model_validator

from dryv.engine.contracts.semantic.foundation.common import (
    ContractModel,
    RoledMetadata,
    SemanticMetadata,
)
from dryv.engine.contracts.semantic.foundation.refs import (
    ApplicationRef,
    FeatureRef,
    GroupRef,
    OperationRef,
    PolicyRef,
    SurfaceRef,
    ThemeRef,
    ViewRef,
)
from dryv.engine.contracts.semantic.foundation.scopes import ScopeFacets
from dryv.engine.contracts.semantic.foundation.usage import Duration

from .execution import ApplicationExecution
from .stores import StoreAccess


class WebSurface(SemanticMetadata):
    kind: Literal["web"] = "web"
    group: GroupRef | None = None
    description: str | None = None


class MobileSurface(SemanticMetadata):
    kind: Literal["mobile"] = "mobile"
    group: GroupRef | None = None
    description: str | None = None


class DesktopSurface(SemanticMetadata):
    kind: Literal["desktop"] = "desktop"
    group: GroupRef | None = None
    description: str | None = None


class CliSurface(SemanticMetadata):
    kind: Literal["cli"] = "cli"
    group: GroupRef | None = None
    description: str | None = None


class EmbeddedSurface(SemanticMetadata):
    kind: Literal["embedded"] = "embedded"
    group: GroupRef | None = None
    description: str | None = None


Surface: TypeAlias = Annotated[
    WebSurface | MobileSurface | DesktopSurface | CliSurface | EmbeddedSurface,
    Field(discriminator="kind"),
]


class ApplicationDestination(ContractModel):
    view: ViewRef
    presentation: str | None = Field(default=None, min_length=1)


class ApplicationTransition(ContractModel):
    source: str = Field(validation_alias="from", serialization_alias="from", min_length=1)
    target: str = Field(validation_alias="to", serialization_alias="to", min_length=1)
    operation: OperationRef | None = None
    kind: Literal["replace", "overlay"] = "replace"


class Feature(RoledMetadata):
    """Cohesive unit of meaning owned by exactly one Group.

    An optional module scope groups features without changing identity. Declarations name their owning Feature
    through ``feature``; membership is a derived reverse index, never authored here.
    """

    role_words: ClassVar[frozenset[str]] = frozenset({"user", "admin", "system"})

    group: GroupRef
    module_scope: str | None = Field(default=None, pattern=r"^[A-Za-z][A-Za-z0-9_]*$")
    # One abstract parent of the same kind; a base owns no declarations.
    extends: FeatureRef | None = None
    abstract: bool = False
    description: str | None = None


class ConsumedOperation(ContractModel):
    application: ApplicationRef
    operation: OperationRef


class ApplicationRelay(ConsumedOperation):
    """The caller must pass every relay policy and all requirements at the target."""

    policies: list[PolicyRef] = Field(min_length=1)
    # exact: the provider's approval still binds the original caller, target and input values.
    # Required when the target operation declares an approval.
    approvals: Literal["exact"] | None = None
    # How long a relayed approval decision is honoured. Only for a target with an approval.
    expiry: Duration | None = None
    # Whether a streamed input or output may be relayed. A target that streams requires true.
    streams: bool = False


class Application(RoledMetadata):
    """Top semantic scope for one application composition."""

    role_words: ClassVar[frozenset[str]] = frozenset(
        {"api", "web", "mobile", "desktop", "cli", "service"}
    )

    group: GroupRef | None = None
    description: str | None = None
    execution: ApplicationExecution | None = None
    stores: list[StoreAccess] = Field(default_factory=list)
    provides: list[OperationRef] = Field(default_factory=list)
    consumes: list[ConsumedOperation] = Field(default_factory=list)
    relays: list[ApplicationRelay] | None = Field(default=None, min_length=1)
    groups: list[GroupRef] = Field(default_factory=list)
    policies: list[PolicyRef] = Field(default_factory=list)
    facets: ScopeFacets | None = None
    surfaces: list[SurfaceRef] = Field(default_factory=list)
    theme: ThemeRef | None = None
    destinations: dict[str, ApplicationDestination] = Field(default_factory=dict)
    transitions: dict[str, ApplicationTransition] = Field(default_factory=dict)

    @model_validator(mode="after")
    def normalize_refs(self) -> Application:
        for name in ("groups", "policies", "surfaces", "provides"):
            values = getattr(self, name)
            unique = {item.ref: item for item in values}
            object.__setattr__(self, name, [unique[ref] for ref in sorted(unique)])
        if self.relays is not None:
            object.__setattr__(
                self, "relays", sorted(self.relays, key=lambda item: item.operation.ref)
            )
        unique_connections = {
            (item.application.ref, item.operation.ref): item for item in self.consumes
        }
        object.__setattr__(
            self, "consumes", [unique_connections[key] for key in sorted(unique_connections)]
        )
        return self
