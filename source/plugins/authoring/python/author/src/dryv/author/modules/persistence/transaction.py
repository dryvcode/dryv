"""Scoped symbolic transaction authoring over existing canonical contracts."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from typing import Generic, TypeVar, overload

from dryv.author.contracts import TransactionQueryState, TransactionValueState
from dryv.author.contracts.foundation.vocabulary import Isolation
from dryv.author.modules.behavior.behavior import PolicyDeclaration
from dryv.author.modules.behavior.handles import (
    Computation,
    ComputationContract,
    Expression,
    Failure,
    ObjectComputation,
    Policy,
    TransactionHandle,
)
from dryv.author.modules.behavior.operations import (
    ArrayOutput,
    InputPort,
    Operation,
    OutputPort,
    ValueOutput,
)
from dryv.author.modules.composition.composition import FeatureDeclaration
from dryv.author.modules.composition.registration import SourceGroup
from dryv.author.modules.foundation.contexts import Context, ObjectSlot, ScalarSlot, slots
from dryv.author.modules.foundation.core import AuthoringError, Declaration
from dryv.author.modules.foundation.values import canonical_literal
from dryv.author.modules.persistence.stores import Store, current
from dryv.author.modules.persistence.transaction_values import (
    Construction,
    ContextBinding,
    FieldBinding,
    ObjectValue,
    Result,
    Scope,
    SymbolicInfo,
    Value,
    bound_values,
    property_value,
)
from dryv.author.modules.persistence.transactions import (
    TransactionBuilder,
    TransactionInput,
    TransactionReference,
    transaction_literal,
    transaction_object,
    transaction_query,
)
from dryv.author.modules.schema.fields import (
    ProjectionSchema,
    Schema,
    schema_ref,
)

InputSchema = TypeVar("InputSchema", bound=Schema)
OutputSchema = TypeVar("OutputSchema", bound=Schema)
T = TypeVar("T")
FieldSchema = TypeVar("FieldSchema", bound=Schema)
C = TypeVar("C", bound=Schema)
ContextType = TypeVar("ContextType", bound=Context)


class Transaction(Generic[InputSchema]):
    def __init__(
        self, raw: TransactionBuilder, input: type[InputSchema] | ProjectionSchema, scope: Scope
    ) -> None:
        self.raw = raw
        self.scope = scope
        self.input = ObjectValue[InputSchema]._object(input, raw.input, scope)

    def literal(self, value: T) -> Value[T]:
        if not self.scope.active:
            raise AuthoringError("Transaction value escaped its scope")
        return Value[T]._of(transaction_literal(canonical_literal(value)), self.scope)

    def object(self, schema: type[C], *values: FieldBinding) -> Construction[C]:
        if not self.scope.active:
            raise AuthoringError("Transaction value escaped its scope")
        bindings = bound_values(schema, values, self.scope)
        if not isinstance(bindings, dict):
            raise AuthoringError("Object construction requires field bindings")
        return Construction[C]._assembled(schema, transaction_object(bindings), self.scope)

    @overload
    def call(
        self,
        name: str,
        operation: Operation[InputPort[C], ArrayOutput[T]],
        *values: FieldBinding | Value[C],
    ) -> Value[list[T]]: ...

    @overload
    def call(self, name: str, operation: Operation[None, ArrayOutput[T]]) -> Value[list[T]]: ...

    @overload
    def call(
        self,
        name: str,
        operation: Operation[InputPort[C], ValueOutput[FieldSchema]],
        *values: FieldBinding | Value[C],
    ) -> ObjectValue[FieldSchema]: ...

    @overload
    def call(
        self, name: str, operation: Operation[None, ValueOutput[FieldSchema]]
    ) -> ObjectValue[FieldSchema]: ...

    @overload
    def call(
        self,
        name: str,
        operation: Operation[InputPort[C], ValueOutput[T]],
        *values: FieldBinding | Value[C],
    ) -> Value[T]: ...

    @overload
    def call(self, name: str, operation: Operation[None, ValueOutput[T]]) -> Value[T]: ...

    @overload
    def call(
        self,
        name: str,
        operation: Operation[InputPort[C], OutputPort[OutputSchema]],
        *values: FieldBinding | Value[C],
    ) -> ObjectValue[OutputSchema]: ...

    @overload
    def call(
        self, name: str, operation: Operation[None, OutputPort[OutputSchema]]
    ) -> ObjectValue[OutputSchema]: ...

    @overload
    def call(
        self,
        name: str,
        operation: Operation[InputPort[C], None],
        *values: FieldBinding | Value[C],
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
        | Operation[None, ValueOutput[T]]
        | Operation[InputPort[C], ValueOutput[FieldSchema]]
        | Operation[None, ValueOutput[FieldSchema]]
        | Operation[InputPort[C], ArrayOutput[T]]
        | Operation[None, ArrayOutput[T]],
        *values: FieldBinding | Value[C],
    ) -> ObjectValue[OutputSchema] | ObjectValue[FieldSchema] | Value[T] | Value[list[T]] | None:
        if operation.ref is None:
            raise AuthoringError("Transaction callees must be explicitly registered")
        if not self.scope.active:
            raise AuthoringError("Transaction value escaped its scope")
        if operation.input is None and values:
            raise AuthoringError("Operation has no input")
        input_schema = None if operation.input is None else operation.input.schema
        output_schema = (
            None
            if operation.output is None or isinstance(operation.output, (ValueOutput, ArrayOutput))
            else operation.output.schema
        )
        raw = self.raw.call(
            name,
            operation.ref,
            {} if input_schema is None else bound_values(input_schema, values, self.scope),
        )
        if isinstance(operation.output, ArrayOutput):
            return Value[list[T]]._of(raw, self.scope)
        if isinstance(operation.output, ValueOutput):
            return property_value(operation.output.value, raw, self.scope)
        return (
            None
            if output_schema is None
            else ObjectValue[OutputSchema]._object(output_schema, raw, self.scope)
        )

    @overload
    def policy(self, policy: Policy[ContextType], field: ScalarSlot[C]) -> ObjectValue[C]: ...

    @overload
    def policy(self, policy: Policy[ContextType], field: ScalarSlot[T]) -> Value[T]: ...

    @overload
    def policy(self, policy: Policy[ContextType], field: ObjectSlot[C]) -> ObjectValue[C]: ...

    def policy(
        self, policy: Policy[ContextType], field: ScalarSlot[T] | ScalarSlot[C] | ObjectSlot[C]
    ) -> Value[T] | ObjectValue[C]:
        if not self.scope.active:
            raise AuthoringError("Transaction value escaped its scope")
        if field.owner is not policy.context:
            raise AuthoringError("Policy slot belongs to a different context")
        declaration = policy.ref.declaration
        if not isinstance(declaration, PolicyDeclaration):
            raise AuthoringError("Expected a policy declaration")
        state = declaration.to_state()
        if (
            state.context is None
            or state.context.provides is None
            or state.context.provides.get(field.name) != field.reference().ref()
        ):
            raise AuthoringError("Policy context property does not match")
        raw = TransactionReference(
            TransactionValueState(kind="policy", policy=policy.ref.ref(), name=field.name)
        )
        return (
            ObjectValue[C]._object(field.schema, raw, self.scope)
            if isinstance(field, ObjectSlot)
            else property_value(field.value, raw, self.scope)
        )

    @overload
    def evaluate(
        self,
        name: str,
        rule: ObjectComputation[ContextType, FieldSchema],
        *bindings: ContextBinding,
    ) -> ObjectValue[FieldSchema]: ...

    @overload
    def evaluate(
        self, name: str, rule: Computation[ContextType, FieldSchema], *bindings: ContextBinding
    ) -> ObjectValue[FieldSchema]: ...

    @overload
    def evaluate(
        self, name: str, rule: Computation[ContextType, T], *bindings: ContextBinding
    ) -> Value[T]: ...

    def evaluate(
        self, name: str, rule: ComputationContract, *bindings: ContextBinding
    ) -> SymbolicInfo:
        if not isinstance(rule, (Computation, ObjectComputation)):
            raise AuthoringError("Transaction evaluation requires a computation declaration")
        raw = self.raw.evaluate(
            name,
            rule.ref,
            context_values(rule.context, bindings, self.scope),
            rule._output_reference,
        )
        shape = rule._output_schema
        if shape is not None:
            return ObjectValue[Schema]._object(shape, raw, self.scope)
        return Value[object]._of(raw, self.scope)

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
            raise AuthoringError("Transaction value escaped its scope")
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
        raise AuthoringError("Transaction value escaped its scope")
    found: dict[str, TransactionReference] = {}
    for binding in bindings:
        if binding.slot.owner is not context:
            raise AuthoringError("Guard slot belongs to a different context")
        if not scope.accepts(binding.value.scope):
            raise AuthoringError("Transaction value escaped its scope")
        if isinstance(binding.slot, ObjectSlot):
            value = binding.value
            expected = binding.slot.schema
            if not isinstance(value, (ObjectValue, Construction)):
                raise AuthoringError("Object context bindings require named object values")
            actual = value.schema
            if actual is not expected and not (
                isinstance(actual, type)
                and isinstance(expected, type)
                and issubclass(actual, expected)
            ):
                raise AuthoringError("Context value belongs to a different schema or projection")
        if binding.slot.name in found:
            raise AuthoringError("Duplicate context binding")
        found[binding.slot.name] = binding.value.raw
    if set(found) != set(slots(context)):
        raise AuthoringError("Missing context bindings")
    return found


def build_transaction(
    group: SourceGroup,
    name: str,
    *,
    store: Store | None,
    isolation: Isolation | None,
    read_only: bool,
    owner: FeatureDeclaration | None = None,
    input: type[InputSchema] | ProjectionSchema,
    output: type[OutputSchema] | ProjectionSchema,
    steps: Callable[[Transaction[InputSchema]], Result[OutputSchema]],
) -> TransactionHandle[InputSchema, OutputSchema]:
    def body(raw: TransactionBuilder) -> TransactionInput:
        scope = Scope()
        try:
            built = steps(Transaction(raw, input, scope))
            if built.schema is not output:
                raise AuthoringError("Transaction result schema does not match")
            return bound_values(output, built.values, scope)
        finally:
            scope.active = False

    query = DeferredTransaction(store, isolation, input, output, body, read_only)
    ref = group.register("queries", name, query, owner)
    group.record(query)
    return TransactionHandle[InputSchema, OutputSchema]._of(ref)


class DeferredTransaction(Declaration):
    def __init__(
        self,
        store: Store | None,
        isolation: Isolation | None,
        input: type[Schema] | ProjectionSchema,
        output: type[Schema] | ProjectionSchema,
        body: Callable[[TransactionBuilder], TransactionInput],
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
            transaction_query(
                store=store,
                isolation=None if self.isolation is None else self.isolation.value,
                read_only=self.read_only,
            )
            .input(schema_ref(self.input_schema))
            .output(schema_ref(self.output_schema))
            .steps(self.body)
        )
        return replace(raw.to_state(), group=self._owner_group(), feature=self._owner_feature())
