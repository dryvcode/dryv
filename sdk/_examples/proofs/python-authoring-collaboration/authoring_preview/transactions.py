"""Scoped symbolic transaction authoring over existing canonical contracts."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Generic, Protocol, TypeVar, overload

import dryv_author as author
from dryv_author.core import Declaration
from dryv_author.state import TransactionQueryState, TransactionValueState
from dryv_author.transactions import TransactionBuilder, TransactionReference

from .change import Change, HookBinding
from .change import binding as change_binding
from .contexts import Context, ObjectSlot, ScalarSlot, Slot, slots
from .contracts import Computation, Expression, Failure, Policy, TransactionHandle
from .foundation import Field, FieldInfo, Schema, fields_of, schema_ref
from .operations import InputField, InputPort, Operation, OutputPort, ValueOutput
from .origins import SourceGroup
from .stores import Store, current
from .vocabulary import Isolation

InputSchema = TypeVar("InputSchema", bound=Schema)
OutputSchema = TypeVar("OutputSchema", bound=Schema)
T = TypeVar("T")
C = TypeVar("C", bound=Schema)
ContextType = TypeVar("ContextType", bound=Context)


@dataclass
class Scope:
    active: bool = True
    parent: Scope | None = None

    def accepts(self, source: Scope) -> bool:
        if not self.active or not source.active:
            return False
        scope: Scope | None = self
        while scope is not None:
            if scope is source:
                return True
            scope = scope.parent
        return False


class SymbolicInfo(Protocol):
    @property
    def raw(self) -> TransactionReference: ...

    @property
    def scope(self) -> Scope: ...


@dataclass(frozen=True)
class Value(Generic[T]):
    raw: TransactionReference
    scope: Scope

    def __bool__(self) -> bool:
        raise TypeError("Symbolic values cannot drive Python control flow")


@dataclass(frozen=True)
class ObjectValue(Generic[InputSchema]):
    schema: type[InputSchema]
    raw: TransactionReference
    scope: Scope

    def __bool__(self) -> bool:
        raise TypeError("Symbolic values cannot drive Python control flow")

    def field(self, field: Field[T]) -> Value[T]:
        if not self.scope.active:
            raise author.AuthoringError("Transaction value escaped its scope")
        if field.owner is not self.schema:
            raise author.AuthoringError("Symbolic field belongs to a different schema")
        return Value(self.raw.at(field.name), self.scope)


@dataclass(frozen=True)
class FieldBinding:
    field: FieldInfo
    value: SymbolicInfo


@dataclass(frozen=True)
class ContextBinding:
    slot: Slot
    value: SymbolicInfo


@overload
def bind(field: InputField[T], value: Change[T]) -> HookBinding: ...


@overload
def bind(field: Field[T], value: Value[T]) -> FieldBinding: ...


@overload
def bind(field: ScalarSlot[T], value: Value[T]) -> ContextBinding: ...


@overload
def bind(field: ObjectSlot[C], value: ObjectValue[C]) -> ContextBinding: ...


def bind(
    field: Field[T] | ScalarSlot[T] | ObjectSlot[C] | InputField[T],
    value: Value[T] | ObjectValue[C] | Change[T],
) -> FieldBinding | ContextBinding | HookBinding:
    if isinstance(field, InputField):
        if not isinstance(value, Change):
            raise author.AuthoringError("Storage hook ports require change values")
        return change_binding(field, value)
    if isinstance(value, Change):
        raise author.AuthoringError("Change values require operation input-field targets")
    return ContextBinding(field, value) if isinstance(field, Slot) else FieldBinding(field, value)


@dataclass(frozen=True)
class Result(Generic[OutputSchema]):
    schema: type[OutputSchema]
    values: tuple[FieldBinding, ...]


def result(schema: type[OutputSchema], *values: FieldBinding) -> Result[OutputSchema]:
    return Result(schema, values)


def bound_values(
    schema: type[Schema], values: tuple[FieldBinding, ...], scope: Scope
) -> dict[str, TransactionReference]:
    found: dict[str, TransactionReference] = {}
    for binding in values:
        if not scope.accepts(binding.value.scope):
            raise author.AuthoringError("Transaction value escaped its scope")
        if binding.field.owner is not schema:
            raise author.AuthoringError("Binding field belongs to a different schema")
        if binding.field.name in found:
            raise author.AuthoringError(f"Duplicate binding: {binding.field.name}")
        found[binding.field.name] = binding.value.raw
    required = {
        name for name, field in fields_of(schema).items() if not field.spec.to_state().optional
    }
    if not required <= found.keys():
        raise author.AuthoringError(
            f"Missing bindings: {', '.join(sorted(required - found.keys()))}"
        )
    return found


class Transaction(Generic[InputSchema]):
    def __init__(self, raw: TransactionBuilder, input: type[InputSchema], scope: Scope) -> None:
        self.raw = raw
        self.scope = scope
        self.input = ObjectValue(input, raw.input, scope)

    @overload
    def call(
        self, name: str, operation: Operation[InputPort[C], ValueOutput[T]], *values: FieldBinding
    ) -> Value[T]: ...

    @overload
    def call(self, name: str, operation: Operation[None, ValueOutput[T]]) -> Value[T]: ...

    @overload
    def call(
        self,
        name: str,
        operation: Operation[InputPort[C], OutputPort[OutputSchema]],
        *values: FieldBinding,
    ) -> ObjectValue[OutputSchema]: ...

    @overload
    def call(
        self, name: str, operation: Operation[None, OutputPort[OutputSchema]]
    ) -> ObjectValue[OutputSchema]: ...

    @overload
    def call(
        self, name: str, operation: Operation[InputPort[C], None], *values: FieldBinding
    ) -> None: ...

    @overload
    def call(self, name: str, operation: Operation[None, None]) -> None: ...

    def call(
        self,
        name: str,
        operation: Operation[InputPort[C], OutputPort[OutputSchema]]
        | Operation[None, OutputPort[OutputSchema]]
        | Operation[InputPort[C], None]
        | Operation[None, None]
        | Operation[InputPort[C], ValueOutput[T]]
        | Operation[None, ValueOutput[T]],
        *values: FieldBinding,
    ) -> ObjectValue[OutputSchema] | Value[T] | None:
        if operation.ref is None:
            raise author.AuthoringError("Transaction callees must be explicitly registered")
        if not self.scope.active:
            raise author.AuthoringError("Transaction value escaped its scope")
        if operation.input is None and values:
            raise author.AuthoringError("Operation has no input")
        input_schema = None if operation.input is None else operation.input.schema
        output_schema = (
            None
            if operation.output is None or isinstance(operation.output, ValueOutput)
            else operation.output.schema
        )
        if input_schema is not None and not isinstance(input_schema, type):
            raise author.AuthoringError("Transaction bindings currently require class projections")
        if output_schema is not None and not isinstance(output_schema, type):
            raise author.AuthoringError("Transaction results currently require class projections")
        raw = self.raw.call(
            name,
            operation.ref,
            {} if input_schema is None else bound_values(input_schema, values, self.scope),
        )
        if isinstance(operation.output, ValueOutput):
            return Value(raw, self.scope)
        return None if output_schema is None else ObjectValue(output_schema, raw, self.scope)

    @overload
    def policy(self, policy: Policy[ContextType], field: ScalarSlot[T]) -> Value[T]: ...

    @overload
    def policy(self, policy: Policy[ContextType], field: ObjectSlot[C]) -> ObjectValue[C]: ...

    def policy(
        self, policy: Policy[ContextType], field: ScalarSlot[T] | ObjectSlot[C]
    ) -> Value[T] | ObjectValue[C]:
        if not self.scope.active:
            raise author.AuthoringError("Transaction value escaped its scope")
        if field.owner is not policy.context:
            raise author.AuthoringError("Policy slot belongs to a different context")
        declaration = policy.ref.declaration
        if not isinstance(declaration, author.PolicyDeclaration):
            raise author.AuthoringError("Expected a policy declaration")
        state = declaration.to_state()
        if (
            state.context is None
            or state.context.provides is None
            or state.context.provides.get(field.name) != field.reference().ref()
        ):
            raise author.AuthoringError("Policy context property does not match")
        raw = TransactionReference(
            TransactionValueState(kind="policy", policy=policy.ref.ref(), name=field.name)
        )
        return (
            ObjectValue(field.schema, raw, self.scope)
            if isinstance(field, ObjectSlot)
            else Value(raw, self.scope)
        )

    def evaluate(
        self, name: str, rule: Computation[ContextType, T], *bindings: ContextBinding
    ) -> Value[T]:
        raw = self.raw.evaluate(
            name, rule.ref, context_values(rule.context, bindings, self.scope), rule.output.ref
        )
        return Value(raw, self.scope)

    def require(
        self, rule: Expression[ContextType], failure: Failure, *bindings: ContextBinding
    ) -> None:
        self.raw.require(rule.ref, context_values(rule.context, bindings, self.scope), failure.ref)

    def branch(
        self,
        name: str,
        rule: Expression[ContextType],
        *bindings: ContextBinding,
        yes: Callable[[Transaction[InputSchema]], None],
        no: Callable[[Transaction[InputSchema]], None] | None = None,
    ) -> None:
        contexts = context_values(rule.context, bindings, self.scope)
        self.raw.branch(
            name, rule.ref, contexts, self.child(yes), None if no is None else self.child(no)
        )

    def savepoint(
        self,
        name: str,
        body: Callable[[Transaction[InputSchema]], None],
        *,
        recover: tuple[Failure, ...] = (),
    ) -> None:
        if not self.scope.active:
            raise author.AuthoringError("Transaction value escaped its scope")
        self.raw.savepoint(name, self.child(body), recover=tuple(item.ref for item in recover))

    def child(
        self, configure: Callable[[Transaction[InputSchema]], None]
    ) -> Callable[[TransactionBuilder], None]:
        def build(raw: TransactionBuilder) -> None:
            scope = Scope(parent=self.scope)
            try:
                configure(Transaction(raw, self.input.schema, scope))
            finally:
                scope.active = False

        return build


def context_values(
    context: type[Context], bindings: tuple[ContextBinding, ...], scope: Scope
) -> dict[str, TransactionReference]:
    if not scope.active:
        raise author.AuthoringError("Transaction value escaped its scope")
    found: dict[str, TransactionReference] = {}
    for binding in bindings:
        if binding.slot.owner is not context:
            raise author.AuthoringError("Guard slot belongs to a different context")
        if not scope.accepts(binding.value.scope):
            raise author.AuthoringError("Transaction value escaped its scope")
        if binding.slot.name in found:
            raise author.AuthoringError("Duplicate context binding")
        found[binding.slot.name] = binding.value.raw
    if set(found) != set(slots(context)):
        raise author.AuthoringError("Missing context bindings")
    return found


def build_transaction(
    group: SourceGroup,
    name: str,
    *,
    store: Store | None,
    isolation: Isolation | None,
    read_only: bool,
    owner: author.FeatureDeclaration | None = None,
    input: type[InputSchema],
    output: type[OutputSchema],
    steps: Callable[[Transaction[InputSchema]], Result[OutputSchema]],
) -> TransactionHandle[InputSchema, OutputSchema]:
    def body(raw: TransactionBuilder) -> object:
        scope = Scope()
        try:
            built = steps(Transaction(raw, input, scope))
            if built.schema is not output:
                raise author.AuthoringError("Transaction result schema does not match")
            return bound_values(output, built.values, scope)
        finally:
            scope.active = False

    query = DeferredTransaction(store, isolation, input, output, body, read_only)
    ref = group.register("queries", name, query, owner)
    group.record(query)
    return TransactionHandle(ref)


class DeferredTransaction(Declaration):
    def __init__(
        self,
        store: Store | None,
        isolation: Isolation | None,
        input: type[Schema],
        output: type[Schema],
        body: Callable[[TransactionBuilder], object],
        read_only: bool = False,
    ) -> None:
        super().__init__("query")
        self.store = store
        self.isolation = isolation
        self.input_schema = input
        self.output_schema = output
        self.body = body
        self.read_only = read_only

    def to_state(self) -> TransactionQueryState:
        store = current().target(self._owner_group(), self.store)
        raw = (
            author.transaction_query(
                store=store,
                isolation=None if self.isolation is None else self.isolation.value,
                read_only=self.read_only,
            )
            .input(schema_ref(self.input_schema))
            .output(schema_ref(self.output_schema))
            .steps(self.body)
        )
        return replace(raw.to_state(), group=self._owner_group(), feature=self._owner_feature())
