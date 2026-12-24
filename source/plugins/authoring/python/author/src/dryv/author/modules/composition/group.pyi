"""Type stub: the registration methods of a group, typed as callables on the class and on instances.

A group written as a class (`class Docs(Domain)`) answers `@Docs.operation`: its methods are bound. A checker reading
the plain methods would see them unbound, so every public method here is a callable attribute instead.
The names must match `group.py`; `test_group_stub.py` checks that.
"""

from __future__ import annotations

import builtins
from collections.abc import Callable, Sequence
from typing import TYPE_CHECKING, Any, Literal, Protocol, Self, TypeVar, overload

if TYPE_CHECKING:
    from dryv.author.modules.composition.app import App
    from dryv.author.modules.composition.facets import HttpScope
    from dryv.author.modules.interface.facets import Http, OperationFacets, Rpc, Schedule, WebSocket
from dryv.author.contracts import EventDelivery, RegistryName, TrustedKeyState
from dryv.author.contracts.foundation.metadata import KindChoice, Note
from dryv.author.contracts.foundation.vocabulary import (
    Isolation,
    ProjectionPurpose,
    SchemaRole,
)
from dryv.author.modules.behavior.behavior import (
    DurationInput,
    UnknownProperties,
)
from dryv.author.modules.behavior.events import Event
from dryv.author.modules.behavior.handles import (
    Calculation,
    Computation,
    EitherPolicy,
    Expression,
    Failure,
    ObjectComputation,
    Policy,
    ReadHandle,
    TransactionHandle,
)
from dryv.author.modules.behavior.operations import NamedOperation, Operation
from dryv.author.modules.behavior.workflows import Workflow
from dryv.author.modules.composition import declarative
from dryv.author.modules.composition.composition import FeatureDeclaration
from dryv.author.modules.composition.registration import SourceGroup
from dryv.author.modules.composition.scope import Scope
from dryv.author.modules.foundation.contexts import (
    Context,
    Environment,
    Expr,
    NoContext,
    ObjectExpr,
)
from dryv.author.modules.foundation.core import Declaration, Ref
from dryv.author.modules.foundation.enum_registration import (
    EnumBuilder,
    EnumDecorator,
    EnumRule,
)
from dryv.author.modules.foundation.property import Property, RuleProperty
from dryv.author.modules.foundation.types import Generic, TypeInfo
from dryv.author.modules.foundation.types import Parameter as TypeParameter
from dryv.author.modules.foundation.values import PropertyInfo, PropertySpec
from dryv.author.modules.interaction.themes import Theme
from dryv.author.modules.interaction.views import Surface, View
from dryv.author.modules.persistence.mutation import FailureProfile
from dryv.author.modules.persistence.reads import Member
from dryv.author.modules.persistence.reads import Read as read
from dryv.author.modules.persistence.stores import GroupFacets, StorageScope, Store
from dryv.author.modules.persistence.transaction import Transaction
from dryv.author.modules.persistence.transaction_values import Result
from dryv.author.modules.schema.fields import (
    FieldInfo,
    ProjectionSchema,
    Schema,
)
from dryv.author.modules.schema.metadata import SchemaExample
from dryv.author.modules.schema.projection import Projection

T = TypeVar("T")
S = TypeVar("S", bound=Schema)
Op = TypeVar("Op", bound=declarative.Operation)
ContextType = TypeVar("ContextType", bound=Context)
InputSchema = TypeVar("InputSchema", bound=Schema)
P = TypeVar("P")
Q = TypeVar("Q")
OutputSchema = TypeVar("OutputSchema", bound=Schema)
_META_WORDS = ("tags", "roles", "notes")
_FAILURE_WORDS = frozenset({"code", "payload", *_META_WORDS})
_POLICY_WORDS = frozenset(
    {"rule", "decides", "custom", "includes", "requires", "provides", *_META_WORDS}
)
_EVENT_WORDS = frozenset({"payload", "delivery", *_META_WORDS})
_OPERATION_WORDS = frozenset(
    {
        "input",
        "output",
        "policies",
        "requires",
        "failures",
        "emits",
        "on",
        "facets",
        *_META_WORDS,
        "cache",
        "cost",
        "timeout",
        "background",
        "audit",
        "authenticated",
        "across",
        "clears",
        "reads",
        "paging",
    }
)

def _with_streams(members: tuple[Any, ...]) -> tuple[type[Schema], list[str]]: ...
def _class_words(schema: type, word: str) -> tuple[Any, ...]: ...
def _seconds(value: object) -> int: ...

class __Declarations_generic(Protocol):
    def __call__(
        self, name: str, *, parameters: tuple[TypeParameter, ...], body: TypeInfo
    ) -> Generic: ...

class __Declarations_property(Protocol):
    @overload
    def __call__(self, name: PropertySpec[T], /) -> Callable[[type], RuleProperty[T]]: ...
    @overload
    def __call__(self, name: EnumBuilder | EnumRule, /) -> Callable[[type[P]], type[P]]: ...
    @overload
    def __call__(self, name: str, value: PropertySpec[T]) -> Property[T]: ...
    @overload
    def __call__(self, name: str) -> Callable[[type[P]], type[P]]: ...
    @overload
    def __call__(self, name: str, value: EnumBuilder) -> EnumDecorator: ...

class __Declarations_schema(Protocol):
    @overload
    def __call__(self, name: type[S], /) -> type[S]: ...
    @overload
    def __call__(
        self,
        name: str | None = None,
        *,
        role: SchemaRole | None = None,
        abstract: bool = False,
        query: ReadHandle | None = None,
        selection: tuple[Member | FieldInfo, ...] = (),
        description: str | None = None,
        tags: tuple[str, ...] = (),
        notes: tuple[Note, ...] = (),
        examples: tuple[SchemaExample, ...] = (),
    ) -> Callable[[type[S]], type[S]]: ...
    @builtins.property
    def projection(self) -> __Declarations_projection: ...

class __Declarations_projection(Protocol):
    @overload
    def __call__(self, name: type[Schema], /) -> Callable[[type], type[Schema]]: ...
    @overload
    def __call__(
        self,
        name: str,
        *,
        source: type[Schema],
        purpose: ProjectionPurpose,
        policies: tuple[Policy[ContextType], ...] = (),
        description: str | None = None,
        tags: tuple[str, ...] = (),
        notes: tuple[Note, ...] = (),
        examples: tuple[SchemaExample, ...] = (),
    ) -> Callable[[type[S]], type[S]]: ...
    @overload
    def __call__(
        self,
        name: str,
        value: Projection,
        *,
        description: str | None = None,
        tags: tuple[str, ...] = (),
        notes: tuple[Note, ...] = (),
        examples: tuple[SchemaExample, ...] = (),
    ) -> ProjectionSchema: ...

_Facet = Http | Rpc | WebSocket | Schedule | OperationFacets
_Requirement = Policy[Any] | EitherPolicy

class __Declarations_operation(Protocol):
    @overload
    def __call__(
        self,
        name: str,
        *,
        input: type[Schema] | ProjectionSchema | Sequence[type[Schema]] | None = None,
        output: type[Schema] | ProjectionSchema | Property[Any] | None = None,
        requires: _Requirement | Sequence[_Requirement] | None = None,
        failures: Failure | Sequence[Failure] | None = None,
        emits: Event[Any] | Sequence[Event[Any]] | None = None,
        facets: _Facet | Sequence[_Facet] | None = None,
    ) -> NamedOperation: ...
    @overload
    def __call__(self, name: str, value: Operation[P, Q]) -> Operation[P, Q]: ...
    @overload
    # The registered handle, or the class itself when it is abstract so that a child can extend it.
    def __call__(self, name: type[Op], /) -> type[Op]: ...

class __Declarations_event(Protocol):
    @overload
    def __call__(
        self, name: str, *, payload: type[S], delivery: EventDelivery | None = None
    ) -> Event[S]: ...
    @overload
    def __call__(
        self, name: str, *, payload: Property[T], delivery: EventDelivery | None = None
    ) -> Event[T]: ...
    @overload
    def __call__(
        self, name: str, *, payload: None = None, delivery: EventDelivery | None = None
    ) -> Event[None]: ...
    @overload
    def __call__(self, name: str, value: Event[T]) -> Event[T]: ...
    @overload
    def __call__(self, name: type[declarative.Event], /) -> Event[Any]: ...

class __Declarations_failure(Protocol):
    @overload
    def __call__(
        self,
        name: str,
        code: str | None = None,
        *,
        payload: PropertyInfo | type[Schema] | None = None,
        description: str | None = None,
    ) -> Failure: ...
    @overload
    def __call__(self, name: type[declarative.Failure], /) -> Failure: ...

class __Declarations_policy(Protocol):
    @overload
    def __call__(self, name: type[declarative.Policy], /) -> Policy[Any]: ...
    @overload
    def __call__(
        self,
        name: str,
        *,
        provides: type[ContextType],
        requires: type[Context] | None = None,
        rule: Expression[Context] | None = None,
        decides: Operation[P, Q] | None = None,
        custom: bool = False,
        includes: tuple[Policy[Context], ...] = (),
    ) -> Policy[ContextType]: ...
    @overload
    def __call__(
        self,
        name: str,
        *,
        requires: type[Context] | None = None,
        rule: Expression[Context] | None = None,
        decides: Operation[P, Q] | None = None,
        custom: bool = False,
        includes: tuple[Policy[Context], ...] = (),
    ) -> Policy[NoContext]: ...

class __Declarations_view(Protocol):
    def __call__(self, name: str, value: View) -> View: ...

class __Declarations_workflow(Protocol):
    @overload
    def __call__(self, name: type[Workflow]) -> Workflow: ...
    @overload
    def __call__(self, name: str, value: Workflow) -> Workflow: ...

class __Declarations_read(Protocol):
    def __call__(self, name: str, value: read) -> ReadHandle: ...

class __Declarations_expression(Protocol):
    @overload
    def __call__(self, name: str, value: Expr[bool]) -> Expression[NoContext]: ...
    @overload
    def __call__(
        self,
        name: str,
        *,
        contexts: type[ContextType],
        build: Callable[[Environment[ContextType]], Expr[bool]],
    ) -> Expression[ContextType]: ...

class __Declarations_computation(Protocol):
    @overload
    def __call__(self, name: str, value: Expr[T]) -> Calculation[T]: ...
    @overload
    def __call__(self, name: str, value: Expr[int] | Expr[float]) -> Calculation[int | float]: ...
    @overload
    def __call__(
        self,
        name: str,
        *,
        contexts: type[ContextType],
        output: Property[T],
        build: Callable[[Environment[ContextType]], Expr[T]],
    ) -> Computation[ContextType, T]: ...
    @overload
    def __call__(
        self,
        name: str,
        *,
        contexts: type[ContextType],
        output: type[S],
        build: Callable[[Environment[ContextType]], ObjectExpr[S]],
    ) -> ObjectComputation[ContextType, S]: ...
    @overload
    def __call__(
        self,
        name: str,
        *,
        contexts: type[ContextType],
        output: ProjectionSchema,
        build: Callable[[Environment[ContextType]], ObjectExpr[Schema]],
    ) -> ObjectComputation[ContextType, Schema]: ...

class __Declarations_transaction(Protocol):
    def __call__(
        self,
        name: str,
        *,
        store: Store | None = None,
        isolation: Isolation | None = None,
        read_only: bool = False,
        input: type[InputSchema] | ProjectionSchema,
        output: type[OutputSchema] | ProjectionSchema,
        steps: Callable[[Transaction[InputSchema]], Result[OutputSchema]],
    ) -> TransactionHandle[InputSchema, OutputSchema]: ...

class _Declarations:
    raw: SourceGroup
    owner: FeatureDeclaration | None
    _registered_bases: dict[tuple[str, type], Ref]
    transaction: __Declarations_transaction
    computation: __Declarations_computation
    expression: __Declarations_expression
    read: __Declarations_read
    workflow: __Declarations_workflow
    view: __Declarations_view
    policy: __Declarations_policy
    failure: __Declarations_failure
    event: __Declarations_event
    operation: __Declarations_operation
    projection: __Declarations_projection
    schema: __Declarations_schema
    property: __Declarations_property
    generic: __Declarations_generic

    @builtins.property
    def scope(self) -> Scope: ...
    def __init__(self, group: SourceGroup, owner: FeatureDeclaration | None = None) -> None: ...
    def description(self, value: str) -> Self: ...
    def authenticated(self, value: bool = True) -> Self: ...
    def policies(self, *values: Policy[ContextType]) -> Self: ...
    def timeout(self, seconds: DurationInput) -> Self: ...
    def delivery(self, value: EventDelivery) -> Self: ...
    def rpc(self, value: Rpc) -> Self: ...
    def retry(
        self,
        *,
        max_attempts: int,
        backoff: DurationInput | None = None,
        growth: Literal["fixed", "exponential"] | None = None,
        ceiling: DurationInput | None = None,
        deadline: Literal["attempt", "call"] | None = None,
    ) -> Self: ...
    def rate_limit(self, *, limit: int, window: DurationInput, key: TrustedKeyState) -> Self: ...
    def unknown_properties(self, policy: UnknownProperties) -> Self: ...
    def tags(self, *values: str) -> Self: ...
    def roles(self, *values: str) -> Self: ...
    def notes(self, kind: KindChoice, text: str) -> Self: ...
    def _register(self, registry: RegistryName, name: str, value: Declaration) -> Ref: ...
    def _base_ref(self, registry: str, parent: type) -> Ref: ...
    def _operation_class(self, cls: type[declarative.Operation]) -> Operation[Any, Any]: ...

def _group_name(cls_name: str) -> str: ...

class _Group_feature(Protocol):
    def __call__(
        self,
        name: str,
        *,
        scope: str | None = None,
        extends: Feature | None = None,
        abstract: bool = False,
    ) -> Feature: ...

class _Group_application(Protocol):
    def __call__(self, name: str) -> App: ...

class _Group_parent(Protocol):
    def __call__(self, group: Group) -> Group: ...

class _Group_surface(Protocol):
    def __call__(self, name: str, value: Surface) -> Surface: ...

class _Group_theme(Protocol):
    def __call__(self, name: str, value: Theme) -> Theme: ...

class Group(_Declarations):
    theme: _Group_theme
    surface: _Group_surface
    parent: _Group_parent
    application: _Group_application
    feature: _Group_feature

    def __init_subclass__(cls, abstract: bool = False, **kwargs: Any) -> None: ...
    def __init__(
        self, name: str, *, extends: Group | None = None, abstract: bool = False
    ) -> None: ...
    def _scope_http(self, value: HttpScope) -> None: ...
    def _scope_storage(self, value: StorageScope) -> None: ...
    def _set_scope(self, facets: GroupFacets) -> Group: ...

class Feature(_Declarations):
    declaration: FeatureDeclaration
    def __init__(self, group: SourceGroup, raw: FeatureDeclaration) -> None: ...
    def failure_defaults(
        self, *profiles: FailureProfile, writes: FailureProfile | None = None
    ) -> Self: ...
    def description(self, value: str) -> Self: ...

group = Group
