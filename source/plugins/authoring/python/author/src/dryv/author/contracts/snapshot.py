"""Typed authored snapshot contracts."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, TypeAlias

from dryv.author.contracts.behavior.event import EventState
from dryv.author.contracts.behavior.expression import ExpressionState
from dryv.author.contracts.behavior.failure import FailureState
from dryv.author.contracts.behavior.operation import OperationState
from dryv.author.contracts.behavior.policy import PolicyState
from dryv.author.contracts.behavior.workflow import WorkflowState
from dryv.author.contracts.composition.application import ApplicationState
from dryv.author.contracts.composition.scopes import FeatureState, GroupState
from dryv.author.contracts.foundation.common import (
    DeclarationIdentity,
    DeclarationKind,
    SourceLocation,
)
from dryv.author.contracts.foundation.properties import PropertyState
from dryv.author.contracts.interaction.theme import ThemeState
from dryv.author.contracts.interaction.view import SurfaceState, ViewState
from dryv.author.contracts.persistence.read import QueryState
from dryv.author.contracts.persistence.stores import StoreState
from dryv.author.contracts.persistence.transaction import TransactionQueryState
from dryv.author.contracts.schema.schema import SchemaState

DeclarationState: TypeAlias = (
    PropertyState
    | SchemaState
    | QueryState
    | TransactionQueryState
    | ExpressionState
    | PolicyState
    | FailureState
    | EventState
    | OperationState
    | ViewState
    | WorkflowState
    | SurfaceState
    | ThemeState
    | FeatureState
    | ApplicationState
)

RegistryName: TypeAlias = Literal[
    "primitives",
    "enums",
    "composites",
    "literals",
    "unions",
    "records",
    "tuples",
    "generics",
    "temporal",
    "schemas",
    "queries",
    "expressions",
    "policies",
    "failures",
    "events",
    "operations",
    "views",
    "workflows",
    "surfaces",
    "themes",
    "features",
    "applications",
]


@dataclass(frozen=True, slots=True)
class RegisteredDeclaration:
    """One declaration registered in a group registry under a group-local name."""

    registry: RegistryName
    group: str
    name: str
    identity: DeclarationIdentity
    kind: DeclarationKind
    state: DeclarationState
    origin: SourceLocation | None = None


@dataclass(frozen=True, slots=True)
class RegisteredGroup:
    name: str
    identity: DeclarationIdentity
    state: GroupState
    origin: SourceLocation | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class InfoState:
    title: str
    version: str
    description: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class RegisteredApplication:
    name: str
    identity: DeclarationIdentity
    state: ApplicationState
    origin: SourceLocation | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class AuthorState:
    """Complete authored snapshot of one Dryv app."""

    representation_version: str
    author_version: str
    key: str
    info: InfoState
    stores: dict[str, StoreState]
    root_applications: tuple[RegisteredApplication, ...]
    groups: tuple[RegisteredGroup, ...]
    declarations: tuple[RegisteredDeclaration, ...]
    info_origin: SourceLocation | None = None
