"""Proposed module facade. Import from authoring_preview until design review."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import replace
from typing import Literal, Protocol, Self, TypeVar, cast, overload

import dryv_author as author
from dryv_author.core import Declaration
from dryv_author.state import (
    ApplicationExecutionState,
    ApplicationState,
    AuthorState,
    DeclarationIdentity,
    RegistryName,
    SchemaState,
    StoreAccessState,
    StoreReferenceState,
    StoreState,
)

from .capture import detach_snapshot, validate_references
from .change import Change, HookBinding
from .contexts import (
    Context,
    Environment,
    Expr,
    NoContext,
    ObjectExpr,
    ObjectSlot,
    ScalarSlot,
    expression,
    slot,
    slots,
)
from .contracts import Computation, Expression, Failure, Policy, ReadHandle, TransactionHandle
from .event import Emission, EmissionBinding, EmissionValue, Event
from .foundation import (
    Composite,
    Input,
    ProjectionSchema,
    Property,
    PropertyFactory,
    PropertyInfo,
    PropertySpec,
    fields_of,
    register_schema,
    schema_ref,
)
from .foundation import (
    Field as Field,
)
from .foundation import (
    Schema as Schema,
)
from .foundation import (
    field as field,
)
from .foundation import (
    project_field as project_field,
)
from .interaction import Collect, Invoke, Part, Present, Presentation, Surface, View, ViewValue
from .interfaces import Daily as Daily
from .interfaces import Http as Http
from .interfaces import Interval as Interval
from .interfaces import OperationFacets as OperationFacets
from .interfaces import Representation as Representation
from .interfaces import ResponseHeader as ResponseHeader
from .interfaces import Rpc as Rpc
from .interfaces import Schedule as Schedule
from .interfaces import WebSocket as WebSocket
from .interfaces import body as body
from .interfaces import bytes_ as bytes_
from .interfaces import cookie as cookie
from .interfaces import csv as csv
from .interfaces import event_stream as event_stream
from .interfaces import form as form
from .interfaces import header as header
from .interfaces import http as http
from .interfaces import json as json
from .interfaces import multipart as multipart
from .interfaces import path as path
from .interfaces import query as query
from .interfaces import query_object as query_object
from .interfaces import representation as representation
from .interfaces import respond as respond
from .interfaces import response_header as response_header
from .interfaces import text as text
from .interfaces import xml as xml
from .mutation import Assignment as Assignment
from .mutation import DatabaseFailure as DatabaseFailure
from .mutation import FailureProfile as FailureProfile
from .mutation import HttpFailure as HttpFailure
from .mutation import Mutation as Mutation
from .mutation import MutationField as MutationField
from .mutation import assign as assign
from .mutation import current_instant as current_instant
from .mutation import database_failure as database_failure
from .mutation import default_assignment as default_assignment
from .mutation import from_input as from_input
from .mutation import from_policy as from_policy
from .mutation import generated_uuid as generated_uuid
from .mutation import increment as increment
from .mutation import literal_assignment as literal_assignment
from .mutation import map_failure as map_failure
from .operations import InputField, InputPort, Operation, OutputPort, ValueOutput, operation
from .origins import SourceGroup, user_origin
from .partition import Bound, Partition, Partitioning, Series
from .persistence import PendingReference, complete_storage, lower_schema
from .persistence import Relation as Relation
from .persistence import Resolver as Resolver
from .persistence import SchemaFacets as SchemaFacets
from .persistence import Storage as Storage
from .persistence import Storage as storage
from .persistence import relation as relation
from .projection import Projection
from .query.contracts import (
    Argument,
    Arguments,
    Order,
    Parameter,
    Parameters,
    Predicate,
    QueryValue,
    Row,
)
from .reads import Column, Related, Shape, column, computed, count, related, reverse, shape
from .reads import Read as Read
from .reads import Read as read
from .stores import (
    AppScope,
    GroupFacets,
    Resolution,
    StorageScope,
    Store,
    Stores,
    current,
    members,
    resolving,
)
from .stores import Store as store
from .theme import (
    Color,
    Dimension,
    Duration,
    Easing,
    Font,
    Mode,
    Number,
    Shadow,
    Theme,
    Token,
    Tokens,
    Weight,
)
from .transactions import ContextBinding, FieldBinding, ObjectValue, Value, build_transaction
from .transactions import Result as Result
from .transactions import Transaction as Transaction
from .transactions import bind as bind
from .transactions import result as result
from .type import Generic, Type, TypeInfo, definition
from .type import Parameter as TypeParameter
from .vocabulary import (
    Isolation,
    OperationRole,
    Participation,
    ProjectionPurpose,
    SchemaRole,
    StringFilter,
    require_choice,
)
from .workflow import Call, FlowValue, Fork, Join, Nested, Port, Ports, Step, Wait, Workflow

__all__ = [
    "App",
    "Argument",
    "Arguments",
    "Assignment",
    "Bound",
    "Call",
    "Change",
    "Collect",
    "Color",
    "Column",
    "Composite",
    "Computation",
    "Context",
    "ContextBinding",
    "Daily",
    "DatabaseFailure",
    "Dimension",
    "Duration",
    "Easing",
    "Emission",
    "EmissionBinding",
    "EmissionValue",
    "Environment",
    "Event",
    "Expr",
    "Expression",
    "Failure",
    "FailureProfile",
    "Field",
    "FieldBinding",
    "FlowValue",
    "Font",
    "Fork",
    "Generic",
    "Group",
    "GroupFacets",
    "HookBinding",
    "Http",
    "HttpFailure",
    "Input",
    "InputField",
    "InputPort",
    "Interval",
    "Invoke",
    "Isolation",
    "Join",
    "Mode",
    "Mutation",
    "MutationField",
    "Nested",
    "Number",
    "ObjectExpr",
    "ObjectSlot",
    "ObjectValue",
    "Operation",
    "OperationFacets",
    "OperationRole",
    "Order",
    "OutputPort",
    "Parameter",
    "Parameters",
    "Part",
    "Participation",
    "Partition",
    "Partitioning",
    "Policy",
    "Port",
    "Ports",
    "Predicate",
    "Present",
    "Presentation",
    "Project",
    "Projection",
    "ProjectionPurpose",
    "ProjectionSchema",
    "Property",
    "QueryValue",
    "Read",
    "ReadHandle",
    "Related",
    "Relation",
    "Representation",
    "Resolver",
    "ResponseHeader",
    "Result",
    "Row",
    "Rpc",
    "ScalarSlot",
    "Schedule",
    "Schema",
    "SchemaFacets",
    "SchemaRole",
    "Series",
    "Shadow",
    "Shape",
    "Step",
    "Storage",
    "StorageScope",
    "Store",
    "Stores",
    "StringFilter",
    "Surface",
    "Theme",
    "Token",
    "Tokens",
    "Transaction",
    "TransactionHandle",
    "Type",
    "TypeParameter",
    "Value",
    "ValueOutput",
    "View",
    "ViewValue",
    "Wait",
    "WebSocket",
    "Weight",
    "Workflow",
    "app",
    "assign",
    "bind",
    "body",
    "bytes_",
    "column",
    "computed",
    "cookie",
    "count",
    "csv",
    "current_instant",
    "database_failure",
    "default_assignment",
    "event_stream",
    "expression",
    "failure_profile",
    "field",
    "form",
    "from_input",
    "from_policy",
    "generated_uuid",
    "group",
    "header",
    "http",
    "increment",
    "json",
    "literal_assignment",
    "map_failure",
    "multipart",
    "mutation",
    "operation",
    "path",
    "project",
    "project_field",
    "property",
    "query",
    "query_object",
    "read",
    "related",
    "relation",
    "representation",
    "respond",
    "response_header",
    "result",
    "reverse",
    "shape",
    "slot",
    "storage",
    "store",
    "text",
    "xml",
]

T = TypeVar("T")
S = TypeVar("S", bound=Schema)
ContextType = TypeVar("ContextType", bound=Context)
InputSchema = TypeVar("InputSchema", bound=Schema)
P = TypeVar("P")
Q = TypeVar("Q")
OutputSchema = TypeVar("OutputSchema", bound=Schema)
property = PropertyFactory()
mutation = Mutation
failure_profile = FailureProfile


class _Declarations:
    def __init__(self, group: SourceGroup, owner: author.FeatureDeclaration | None = None) -> None:
        self.raw = group
        self.owner = owner

    def _register(self, registry: RegistryName, name: str, value: Declaration) -> author.Ref:
        return self.raw.register(registry, name, value, self.owner)

    def generic(
        self, name: str, *, parameters: tuple[TypeParameter, ...], body: TypeInfo
    ) -> Generic:
        raw = definition(parameters, body)
        ref = self.raw.properties({name: raw}, self.owner)[name]
        self.raw.record(raw)
        return Generic(ref, parameters)

    def property(self, name: str, value: PropertySpec[T]) -> Property[T]:
        ref = self.raw.properties({name: value.declaration}, self.owner)[name]
        self.raw.record(value.declaration)
        return Property(ref)

    def schema(
        self, name: str, *, role: SchemaRole | None = None, abstract: bool = False
    ) -> Callable[[type[S]], type[S]]:
        def decorate(schema: type[S]) -> type[S]:
            return register_schema(
                self.raw, name, schema, role=role, abstract=abstract, owner=self.owner
            )

        return decorate

    @overload
    def projection(
        self,
        name: str,
        *,
        source: type[Schema],
        purpose: ProjectionPurpose,
        policies: tuple[Policy[ContextType], ...] = (),
    ) -> Callable[[type[S]], type[S]]: ...

    @overload
    def projection(self, name: str, value: Projection) -> ProjectionSchema: ...

    def projection(
        self,
        name: str,
        value: Projection | None = None,
        *,
        source: type[Schema] | None = None,
        purpose: ProjectionPurpose | None = None,
        policies: tuple[Policy[ContextType], ...] = (),
    ) -> Callable[[type[S]], type[S]] | ProjectionSchema:
        if value is not None:
            if source is not None or purpose is not None or policies:
                raise author.AuthoringError("Use a builder or class projection configuration")
            raw = author.schema().projection(value.snapshot())
            self._register("schemas", name, raw)
            self.raw.record(raw)
            return ProjectionSchema(raw)
        if source is None or purpose is None:
            raise author.AuthoringError("Projection source and purpose are required")
        require_choice(purpose, ProjectionPurpose)

        def decorate(schema: type[S]) -> type[S]:
            fields = fields_of(schema)
            if any(
                item.source is None or item.source.owner is not source for item in fields.values()
            ):
                raise author.AuthoringError(
                    "Projection fields must explicitly reference its source"
                )
            sources = {name: item.source for name, item in fields.items()}
            picked = [item.name for item in sources.values() if item is not None]
            if len(set(picked)) != len(picked):
                raise author.AuthoringError(
                    "A projection cannot select the same source field twice"
                )
            renamed = {
                item.name: name
                for name, item in sources.items()
                if item is not None and item.name != name
            }
            projection = author.projection(schema_ref(source)).purpose(purpose.value)
            projection.pick(*picked).rename(renamed)
            if policies:
                projection.policies(*(item.ref for item in policies))
            for output, member in fields.items():
                original = sources[output]
                assert original is not None
                usage = member.usage
                if (
                    usage.optional is not None
                    or usage.nullable is not None
                    or usage.array is not None
                ):
                    projection.usage(
                        original.name,
                        optional=usage.optional,
                        nullable=usage.nullable,
                        array=usage.array,
                    )
            return register_schema(self.raw, name, schema, projection=projection, owner=self.owner)

        return decorate

    def operation(self, name: str, value: Operation[P, Q]) -> Operation[P, Q]:
        registered = self._register("operations", name, value.raw)
        if not isinstance(registered, author.OperationRef):
            raise author.AuthoringError("Expected an operation registration")
        value.ref = registered
        self.raw.record(value.raw)
        return value

    def event(self, name: str, value: Event[T]) -> Event[T]:
        if value.ref is not None:
            raise author.AuthoringError("Event is already registered")
        value.ref = self._register("events", name, value.raw)
        self.raw.record(value.raw)
        return value

    def failure(
        self,
        name: str,
        code: str,
        *,
        payload: PropertyInfo | type[Schema] | None = None,
        description: str | None = None,
    ) -> Failure:
        raw = author.failure(code)
        if payload is not None:
            raw.payload(payload.ref if isinstance(payload, PropertyInfo) else schema_ref(payload))
        if description is not None:
            raw.description(description)
        ref = self._register("failures", name, raw)
        self.raw.record(raw)
        return Failure(ref)

    @overload
    def policy(
        self,
        name: str,
        *,
        provides: type[ContextType],
        requires: type[Context] | None = None,
        rule: Expression[Context] | None = None,
    ) -> Policy[ContextType]: ...

    @overload
    def policy(
        self,
        name: str,
        *,
        requires: type[Context] | None = None,
        rule: Expression[Context] | None = None,
    ) -> Policy[NoContext]: ...

    def policy(
        self,
        name: str,
        *,
        provides: type[ContextType] | None = None,
        requires: type[Context] | None = None,
        rule: Expression[Context] | None = None,
    ) -> Policy[ContextType] | Policy[NoContext]:
        raw = author.policy()
        if provides is not None:
            raw.provides({key: value.reference() for key, value in slots(provides).items()})
        if requires is not None:
            raw.requires({key: value.reference() for key, value in slots(requires).items()})
        if rule is not None:
            raw.rule(rule.ref)
        ref = self._register("policies", name, raw)
        self.raw.record(raw)
        return Policy(ref, NoContext) if provides is None else Policy(ref, provides)

    def view(self, name: str, value: View) -> View:
        if value.ref is not None:
            raise author.AuthoringError("View is already registered")
        value.ref = self._register("views", name, value.raw)
        self.raw.record(value.raw)
        return value

    def workflow(self, name: str, value: Workflow) -> Workflow:
        if value.ref is not None:
            raise author.AuthoringError("Workflow is already registered")
        value.ref = self._register("workflows", name, value.raw)
        self.raw.record(value.raw)
        return value

    def read(self, name: str, value: read) -> ReadHandle:
        ref = self._register("queries", name, value.raw)
        self.raw.record(value.raw)
        return ReadHandle(ref)

    @overload
    def expression(self, name: str, value: Expr[bool]) -> Expression[NoContext]: ...

    @overload
    def expression(
        self,
        name: str,
        *,
        contexts: type[ContextType],
        build: Callable[[Environment[ContextType]], Expr[bool]],
    ) -> Expression[ContextType]: ...

    def expression(
        self,
        name: str,
        value: Expr[bool] | None = None,
        *,
        contexts: type[ContextType] | None = None,
        build: Callable[[Environment[ContextType]], Expr[bool]] | None = None,
    ) -> Expression[ContextType] | Expression[NoContext]:
        if value is not None and contexts is None and build is None:
            ref = self._register("expressions", name, value.raw)
            self.raw.record(value.raw)
            return Expression(ref, NoContext)
        if value is not None or contexts is None or build is None:
            raise author.AuthoringError("Use a literal expression or explicit context and builder")
        built = build(Environment(contexts)).raw
        ref = self._register("expressions", name, built)
        self.raw.record(built)
        return Expression(ref, contexts)

    def computation(
        self,
        name: str,
        *,
        contexts: type[ContextType],
        output: Property[T],
        build: Callable[[Environment[ContextType]], Expr[T]],
    ) -> Computation[ContextType, T]:
        built = build(Environment(contexts)).raw
        ref = self._register("expressions", name, built)
        self.raw.record(built)
        return Computation(ref, contexts, output)

    def transaction(
        self,
        name: str,
        *,
        store: Store | None = None,
        isolation: Isolation | None = None,
        read_only: bool = False,
        input: type[InputSchema],
        output: type[OutputSchema],
        steps: Callable[[Transaction[InputSchema]], Result[OutputSchema]],
    ) -> TransactionHandle[InputSchema, OutputSchema]:
        return build_transaction(
            self.raw,
            name,
            owner=self.owner,
            store=store,
            isolation=isolation,
            read_only=read_only,
            input=input,
            output=output,
            steps=steps,
        )


class Group(_Declarations):
    def __init__(self, name: str) -> None:
        super().__init__(SourceGroup(name))

    def feature(self, name: str) -> Feature:
        raw = self.raw.feature(name)
        self.raw.record(raw)
        return Feature(self.raw, raw)

    def facets(self, facets: GroupFacets) -> Group:
        self.raw.scope_facets = facets
        return self

    def parent(self, group: Group) -> Group:
        self.raw.parent(group.raw)
        return self

    def surface(self, name: str, value: Surface) -> Surface:
        if value.ref is not None:
            raise author.AuthoringError("Surface is already registered")
        value.ref = self.raw.surfaces({name: value.raw})[name]
        self.raw.record(value.raw)
        return value

    def theme(self, name: str, value: Theme) -> Theme:
        if value.ref is not None:
            raise author.AuthoringError("Theme is already registered")
        value.ref = self.raw.themes({name: value.raw})[name]
        self.raw.record(value.raw)
        return value


group = Group


class Feature(_Declarations):
    def __init__(self, group: SourceGroup, raw: author.FeatureDeclaration) -> None:
        super().__init__(group, raw)
        self.declaration = raw

    def failure_defaults(
        self, *profiles: FailureProfile, writes: FailureProfile | None = None
    ) -> Self:
        self.declaration.failure_defaults(
            *(value.raw for value in profiles), writes=None if writes is None else writes.raw
        )
        return self

    def description(self, value: str) -> Self:
        self.declaration.description(value)
        return self


class ProvidedOperation(Protocol):
    ref: author.OperationRef | None


class App:
    """Strict public app constructor; the private subtype preserves SDK capture recognition."""

    def __new__(cls, name: str) -> Self:
        return cast(Self, object.__new__(_App if cls is App else cls))

    def __init__(self, name: str) -> None:
        # Python invokes the returned _App subtype's initializer.
        raise NotImplementedError

    def groups(self, *values: Group) -> Self:
        raise NotImplementedError

    def stores(
        self, collection: type[Stores], /, *collections: type[Stores], default: Store | None = None
    ) -> Self:
        raise NotImplementedError

    def access_store(
        self, name: Store | None = None, *, read: bool = True, write: bool = False
    ) -> Self:
        raise NotImplementedError

    def provides(self, *operations: ProvidedOperation) -> Self:
        raise NotImplementedError

    def consumes(self, provider: App, *operations: ProvidedOperation) -> Self:
        raise NotImplementedError

    def policies(self, *values: Policy[ContextType]) -> Self:
        raise NotImplementedError

    def surfaces(self, *values: Surface) -> Self:
        raise NotImplementedError

    def theme(self, value: Theme) -> Self:
        raise NotImplementedError

    def destination(
        self, name: str, view: View, *, presentation: Presentation | None = None
    ) -> Self:
        raise NotImplementedError

    def transition(
        self,
        name: str,
        source: str,
        target: str,
        *,
        operation: ProvidedOperation | None = None,
        kind: Literal["replace", "overlay"] = "replace",
    ) -> Self:
        raise NotImplementedError

    def execution(self, store: Store | None, *workflows: Workflow) -> Self:
        raise NotImplementedError

    def snapshot(self) -> AuthorState:
        raise NotImplementedError


class _App(author.AppDeclaration, App):
    def groups(self, *values: author.GroupDeclaration | Group) -> Self:
        super().groups(*(value.raw if isinstance(value, Group) else value for value in values))
        return self

    def __init__(self, name: str) -> None:
        super().__init__(name)
        self._origin = user_origin()
        self._info_origin = self._origin
        self.authored_stores: list[Store] = []
        self.default_store: Store | None = None
        self.pending_access: list[tuple[Store | None, bool, bool]] = []
        self.pending_execution: tuple[Store | None, tuple[Workflow, ...]] | None = None

    def stores(
        self,
        values: type[Stores] | Mapping[str, StoreState],
        *collections: type[Stores],
        default: Store | None = None,
    ) -> Self:
        # The subclass keeps the SDK boundary signature; consumers see the strict public App contract.
        if isinstance(values, Mapping):
            raise author.AuthoringError("Author stores with a Stores collection")
        for collection in (values, *collections):
            for declaration in members(collection):
                previous = next(
                    (item for item in self.authored_stores if item.name == declaration.name), None
                )
                if previous is declaration:
                    continue
                if previous is not None:
                    raise author.AuthoringError(f"Duplicate store: {declaration.name}")
                self.authored_stores.append(declaration)
                self._store_definitions[declaration.name] = declaration.definition
        if default is not None:
            if self.default_store is not None and self.default_store is not default:
                raise author.AuthoringError("App has conflicting default store declarations")
            self.default_store = default
        return self

    def access_store(
        self, name: Store | str | None = None, *, read: bool = True, write: bool = False
    ) -> Self:
        if isinstance(name, str):
            raise author.AuthoringError("Store access requires an authored store reference")
        self.pending_access.append((name, read, write))
        return self

    def consumes(
        self,
        provider: author.ApplicationDeclaration | App,
        *operations: author.Ref | ProvidedOperation,
    ) -> Self:
        if not isinstance(provider, _App):
            raise author.AuthoringError("Consumption requires a preview application")
        refs: list[author.Ref] = []
        for value in operations:
            if isinstance(value, author.Ref):
                raise author.AuthoringError("Use typed operation handles")
            if value.ref is None:
                raise author.AuthoringError("Consumed operations must be registered")
            refs.append(value.ref)
        super().consumes(provider, *refs)
        return self

    def policies(self, *values: author.Ref | Policy[ContextType]) -> Self:
        if any(isinstance(item, author.Ref) for item in values):
            raise author.AuthoringError("Use typed policy handles")
        super().policies(*(item.ref if isinstance(item, Policy) else item for item in values))
        return self

    def surfaces(self, *values: author.Ref | Declaration | Surface) -> Self:
        if not all(isinstance(value, Surface) for value in values):
            raise author.AuthoringError("Use typed surface declarations")
        super().surfaces(*(value.reference() for value in values if isinstance(value, Surface)))
        return self

    def theme(self, value: author.Ref | Declaration | Theme) -> Self:
        if not isinstance(value, Theme):
            raise author.AuthoringError("Use a typed theme declaration")
        super().theme(value.reference())
        return self

    def destination(
        self,
        name: str,
        view: author.Ref | Declaration | View,
        *,
        presentation: str | Presentation | None = None,
    ) -> Self:
        if not isinstance(view, View) or isinstance(presentation, str):
            raise author.AuthoringError("Use typed view/presentation declarations")
        if presentation is not None and presentation.view is not view:
            raise author.AuthoringError("Presentation belongs to another view")
        super().destination(
            name, view.reference(), presentation=None if presentation is None else presentation.name
        )
        return self

    def transition(
        self,
        name: str,
        source: str,
        target: str,
        *,
        operation: author.Ref | Declaration | ProvidedOperation | None = None,
        kind: Literal["replace", "overlay"] = "replace",
    ) -> Self:
        if isinstance(operation, (author.Ref, Declaration)):
            raise author.AuthoringError("Use a typed operation declaration")
        if operation is not None and operation.ref is None:
            raise author.AuthoringError("Transition operation must be registered")
        super().transition(
            name, source, target, operation=None if operation is None else operation.ref, kind=kind
        )
        return self

    def execution(self, store: str | Store | None, *workflows: author.Ref | Workflow) -> Self:
        if isinstance(store, str) or any(not isinstance(value, Workflow) for value in workflows):
            raise author.AuthoringError("Use authored execution store and workflow references")
        self.pending_execution = (
            store,
            tuple(value for value in workflows if isinstance(value, Workflow)),
        )
        return self

    def scope(self) -> AppScope:
        return AppScope(
            self.ref(),
            tuple(self.authored_stores),
            self.default_store,
            tuple(group.ref() for group in self._group_map.values()),
        )

    def source_groups(self) -> tuple[SourceGroup, ...]:
        return tuple(group for group in self._group_map.values() if isinstance(group, SourceGroup))

    def to_state(self) -> ApplicationState:
        state = super().to_state()
        accesses: list[StoreAccessState] = []
        for selected, can_read, can_write in self.pending_access:
            target = selected if selected is not None else current().app_default(self.ref())
            if target is None:
                raise author.AuthoringError("App store access requires an unambiguous default")
            if not any(target is item for item in current().apps[self.ref()].stores):
                raise author.AuthoringError("Access store is not composed in this app")
            accesses.append(
                StoreAccessState(
                    store=StoreReferenceState(ref=f"#/stores/{current().named(target)}"),
                    read=can_read,
                    write=can_write,
                )
            )
        execution = None
        if self.pending_execution is not None:
            selected, workflows = self.pending_execution
            target = selected if selected is not None else current().app_default(self.ref())
            if target is None or not any(
                target is item for item in current().apps[self.ref()].stores
            ):
                raise author.AuthoringError("Execution needs a composed, unambiguous store")
            execution = ApplicationExecutionState(
                store=StoreReferenceState(ref=f"#/stores/{current().named(target)}"),
                workflows=tuple(value.reference().ref() for value in workflows),
            )
        return replace(state, stores=tuple(accesses), execution=execution)

    def snapshot(self) -> AuthorState:
        groups = self.source_groups()
        with resolving(Resolution((self.scope(),), tuple(group.scope() for group in groups))):
            return lower_snapshot(super().snapshot(), groups)

    def provides(self, *operations: author.Ref | ProvidedOperation) -> Self:
        refs: list[author.Ref] = []
        for value in operations:
            if isinstance(value, author.Ref):
                refs.append(value)
            elif value.ref is None:
                raise author.AuthoringError("Provided operations must be registered")
            else:
                refs.append(value.ref)
        super().provides(*refs)
        return self


def app(name: str) -> App:
    return App(name)


def lower_snapshot(state: AuthorState, groups: tuple[SourceGroup, ...]) -> AuthorState:
    schemas = {
        raw.identity: schema for group in groups for schema, raw in group.schemas_by_class.items()
    }
    pending: dict[DeclarationIdentity, tuple[PendingReference, ...]] = {}
    local_states = {
        item.identity: lower_schema(schemas[item.identity], item.state, pending)
        for item in state.declarations
        if item.identity in schemas and isinstance(item.state, SchemaState)
    }
    completed = complete_storage(schemas, local_states, pending)
    lowered = replace(
        state,
        declarations=tuple(
            replace(item, state=completed[item.identity]) if item.identity in completed else item
            for item in state.declarations
        ),
    )
    validate_references(lowered)
    return detach_snapshot(lowered)


class Project:
    def __new__(cls, name: str) -> Project:
        return object.__new__(_Project)

    def __init__(self, name: str) -> None:
        raise NotImplementedError

    def stores(
        self, values: type[Stores], *collections: type[Stores], default: Store | None = None
    ) -> Self:
        raise NotImplementedError

    def apps(self, *values: App) -> Self:
        raise NotImplementedError

    def snapshot(self) -> AuthorState:
        raise NotImplementedError


class _Project(author.ProjectDeclaration, Project):
    def __init__(self, name: str) -> None:
        super().__init__(name)
        self.authored_apps: list[_App] = []
        self.authored_stores: list[Store] = []
        self.default_store: Store | None = None

    def stores(
        self,
        values: type[Stores] | Mapping[str, StoreState],
        *collections: type[Stores],
        default: Store | None = None,
    ) -> Self:
        if isinstance(values, Mapping):
            raise author.AuthoringError("Use authored store collections")
        for collection in (values, *collections):
            for item in members(collection):
                prior = next((s for s in self.authored_stores if s.name == item.name), None)
                if prior is not None and prior is not item:
                    raise author.AuthoringError(f"Conflicting store declarations: {item.name}")
                if prior is None:
                    self.authored_stores.append(item)
                    self._store_definitions[item.name] = item.definition
        if default is not None:
            if self.default_store is not None and self.default_store is not default:
                raise author.AuthoringError("Conflicting project defaults")
            self.default_store = default
        return self

    def apps(self, *values: author.AppDeclaration | App) -> Self:
        for value in values:
            if not isinstance(value, _App):
                raise author.AuthoringError("Preview projects require authored preview apps")
            if value not in self.authored_apps:
                self.authored_apps.append(value)
        super().apps(*self.authored_apps)
        return self

    def snapshot(self) -> AuthorState:
        groups = tuple(
            dict.fromkeys(group for app in self.authored_apps for group in app.source_groups())
        )
        with resolving(
            Resolution(
                tuple(
                    replace(
                        app.scope(),
                        stores=tuple(dict.fromkeys((*self.authored_stores, *app.authored_stores))),
                        default=app.default_store or self.default_store,
                    )
                    for app in self.authored_apps
                ),
                tuple(group.scope() for group in groups),
            )
        ):
            return lower_snapshot(super().snapshot(), groups)


project = Project
