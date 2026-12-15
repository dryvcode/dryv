"""Typed declarative transaction programs; authoring never executes database work."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace
from typing import Literal, Self, TypeAlias

from dryv.author.contracts import (
    CanonicalValue,
    StoreReferenceState,
    TransactionFieldState,
    TransactionQueryState,
    TransactionStepState,
    TransactionValueState,
)
from dryv.author.modules.foundation.core import Declaration, Ref, SchemaRef, as_decl_ref


class TransactionReference:
    def __init__(self, state: TransactionValueState) -> None:
        self._source = state

    def at(self, *path: str) -> TransactionReference:
        return TransactionReference(replace(self._source, path=(*self._source.path, *path)))

    def __getattr__(self, name: str) -> TransactionReference:
        return self.at(name)

    def __bool__(self) -> bool:
        raise TypeError("Transaction values are symbolic; use named expressions")


TransactionInput: TypeAlias = (
    TransactionReference | CanonicalValue | Mapping[str, "TransactionInput"]
)


def _binding(value: object) -> TransactionValueState:
    if isinstance(value, TransactionReference):
        return value._source
    if isinstance(value, dict):
        return TransactionValueState(
            kind="object", fields={str(key): _binding(item) for key, item in value.items()}
        )

    def literal(item: object) -> CanonicalValue:
        if item is None or isinstance(item, (str, int, float, bool)):
            return item
        if isinstance(item, (tuple, list)):
            return [literal(child) for child in item]
        raise TypeError("Expected a finite canonical literal or symbolic transaction value")

    return TransactionValueState(kind="literal", value=literal(value))


def transaction_literal(value: CanonicalValue) -> TransactionReference:
    return TransactionReference(TransactionValueState(kind="literal", value=value))


def transaction_object(values: Mapping[str, TransactionInput]) -> TransactionReference:
    return TransactionReference(_binding(dict(values)))


class TransactionBuilder:
    def __init__(self, names: set[str] | None = None) -> None:
        self.input = TransactionReference(TransactionValueState(kind="input"))
        self.declarations: list[TransactionStepState] = []
        self.names = names if names is not None else set()

    def _add(self, step: TransactionStepState) -> None:
        if step.name in self.names:
            raise ValueError("Transaction step names must be unique")
        self.names.add(step.name)
        self.declarations.append(step)

    def call(
        self,
        name: str,
        operation: Ref,
        input: Mapping[str, TransactionInput] | TransactionReference,
    ) -> TransactionReference:
        self._add(
            TransactionStepState(
                name=name,
                kind="call",
                operation=as_decl_ref(operation, frozenset({"operation"}), "transaction call"),
                input=_binding(input),
            )
        )
        return TransactionReference(TransactionValueState(kind="step", step=name))

    def data(
        self,
        name: str,
        kind: Literal["get", "create", "update", "delete"],
        target: Ref,
        *,
        select: Mapping[str, TransactionInput] | None = None,
        set: Mapping[str, TransactionInput] | None = None,
        missing: Ref | None = None,
    ) -> TransactionReference:
        def fields(
            values: Mapping[str, TransactionInput] | None,
        ) -> tuple[TransactionFieldState, ...]:
            return tuple(
                TransactionFieldState(field, _binding(value))
                for field, value in (values or {}).items()
            )

        self._add(
            TransactionStepState(
                name=name,
                kind=kind,
                target=as_decl_ref(target, frozenset({"schema"}), "transaction record"),
                select=fields(select),
                set=fields(set),
                failure=None
                if missing is None
                else as_decl_ref(missing, frozenset({"failure"}), "transaction failure"),
                input=_binding({}),
            )
        )
        return TransactionReference(TransactionValueState(kind="step", step=name))

    def emit(
        self,
        name: str,
        event: Ref,
        payload: Mapping[str, TransactionInput] | TransactionReference,
    ) -> None:
        self._add(
            TransactionStepState(
                name=name,
                kind="emit",
                event=as_decl_ref(event, frozenset({"event"}), "transaction event"),
                input=_binding(payload),
            )
        )

    def require(self, rule: Ref, contexts: Mapping[str, TransactionInput], failure: Ref) -> None:
        self._add(
            TransactionStepState(
                name=f"require_{len(self.names)}",
                kind="require",
                rule=as_decl_ref(rule, frozenset({"expression"}), "transaction rule"),
                failure=as_decl_ref(failure, frozenset({"failure"}), "transaction failure"),
                input=_binding(contexts),
            )
        )

    def evaluate(
        self, name: str, rule: Ref, contexts: Mapping[str, TransactionInput], output: Ref
    ) -> TransactionReference:
        self._add(
            TransactionStepState(
                name=name,
                kind="evaluate",
                rule=as_decl_ref(rule, frozenset({"expression"}), "transaction rule"),
                output=output.ref(),
                input=_binding(contexts),
            )
        )
        return TransactionReference(TransactionValueState(kind="step", step=name))

    def branch(
        self,
        name: str,
        rule: Ref,
        contexts: Mapping[str, TransactionInput],
        yes: Callable[[TransactionBuilder], None],
        no: Callable[[TransactionBuilder], None] | None = None,
    ) -> None:
        left = TransactionBuilder(self.names)
        right = TransactionBuilder(self.names)
        yes(left)
        if no:
            no(right)
        self._add(
            TransactionStepState(
                name=name,
                kind="branch",
                rule=as_decl_ref(rule, frozenset({"expression"}), "transaction rule"),
                input=_binding(contexts),
                steps=tuple(left.declarations),
                otherwise=tuple(right.declarations),
            )
        )

    def savepoint(
        self, name: str, body: Callable[[TransactionBuilder], None], *, recover: Sequence[Ref] = ()
    ) -> None:
        child = TransactionBuilder(self.names)
        body(child)
        self._add(
            TransactionStepState(
                name=name,
                kind="savepoint",
                input=_binding({}),
                steps=tuple(child.declarations),
                recover=tuple(
                    as_decl_ref(item, frozenset({"failure"}), "savepoint failure")
                    for item in recover
                ),
            )
        )


class TransactionQueryDeclaration(Declaration):
    def __init__(
        self,
        store: str,
        isolation: Literal["read-committed", "repeatable-read", "serializable", "snapshot"] | None,
        read_only: bool,
    ) -> None:
        super().__init__("query")
        self._store = store
        self._isolation: (
            Literal["read-committed", "repeatable-read", "serializable", "snapshot"] | None
        ) = isolation
        self._read_only = read_only
        self._input: SchemaRef | None = None
        self._output: SchemaRef | None = None
        self._body: tuple[TransactionStepState, ...] = ()
        self._result: TransactionValueState | None = None

    def input(self, value: SchemaRef) -> Self:
        self._input = value
        return self

    def output(self, value: SchemaRef) -> Self:
        self._output = value
        return self

    def steps(self, configure: Callable[[TransactionBuilder], TransactionInput]) -> Self:
        builder = TransactionBuilder()
        self._result = _binding(configure(builder))
        self._body = tuple(builder.declarations)
        return self

    def to_state(self) -> TransactionQueryState:
        if self._input is None or self._output is None or self._result is None:
            raise ValueError("Transaction requires input, output and steps")
        return TransactionQueryState(
            group=self._owner_group(),
            feature=self._owner_feature(),
            store=StoreReferenceState(ref=f"#/stores/{self._store}"),
            isolation=self._isolation,
            read_only=self._read_only,
            input=self._input.ref(),
            output=self._output.ref(),
            steps=self._body,
            result=self._result,
        )


def transaction_query(
    *,
    store: str,
    isolation: Literal["read-committed", "repeatable-read", "serializable", "snapshot"]
    | None = None,
    read_only: bool = False,
) -> TransactionQueryDeclaration:
    return TransactionQueryDeclaration(store, isolation, read_only)
