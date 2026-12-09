"""Registry index: author identities to canonical pointers, plus schema/query facts."""

from __future__ import annotations

from dataclasses import dataclass

from dryv.author.contracts import (
    AuthorState,
    BooleanPropertyState,
    CompositePropertyState,
    DeclarationIdentity,
    DeclarationKind,
    DeclRef,
    EnumPropertyState,
    LiteralPropertyState,
    NumberPropertyState,
    OperationState,
    RegistryName,
    SchemaFieldState,
    SchemaState,
    StringPropertyState,
    TemporalPropertyState,
)


class AuthoringValidationError(ValueError):
    """Raised when authored declarations cannot be lowered to canonical Runtime IR."""


_ROOTS: dict[DeclarationKind, str] = {
    "group": "#/groups/",
    "schema": "#/schemas/",
    "query": "#/queries/",
    "expression": "#/expressions/",
    "policy": "#/policies/",
    "failure": "#/failures/",
    "event": "#/events/",
    "operation": "#/operations/",
    "view": "#/views/",
    "workflow": "#/workflows/",
    "surface": "#/surfaces/",
    "theme": "#/themes/",
    "feature": "#/features/",
    "application": "#/applications/",
    "primitive": "#/properties/primitives/",
    "enum": "#/properties/enums/",
    "composite": "#/properties/composites/",
    "literal": "#/properties/literals/",
    "union": "#/properties/unions/",
    "record": "#/properties/records/",
    "tuple": "#/properties/tuples/",
    "generic": "#/properties/generics/",
    "temporal": "#/properties/temporal/",
}

BASE_OPERATORS = ("equal", "not-equal", "in", "not-in")
STRING_OPERATORS = (*BASE_OPERATORS, "contains", "starts-with", "ends-with")
NUMBER_OPERATORS = (
    *BASE_OPERATORS,
    "greater-than",
    "greater-than-or-equal",
    "less-than",
    "less-than-or-equal",
    "between",
)
TEMPORAL_OPERATORS = (*BASE_OPERATORS, "before", "after", "between")
NULLABLE_OPERATORS = ("is-null", "is-not-null")
OPTIONAL_OPERATORS = ("exists", "not-exists")
ARRAY_OPERATORS = ("contains", "contains-any", "contains-all", "is-empty", "is-not-empty")


@dataclass(frozen=True, slots=True)
class QueryCapabilities:
    operators: tuple[str, ...]
    sortable: bool
    searchable: bool
    nested: bool


_NONE = QueryCapabilities((), False, False, False)


@dataclass(frozen=True, slots=True)
class _Registered:
    kind: DeclarationKind
    name: str


def _token(value: str) -> str:
    return value.replace("~", "~0").replace("/", "~1")


class RegistryIndex:
    def __init__(self, state: AuthorState) -> None:
        self._identities: dict[int, _Registered] = {}
        self._names: set[tuple[DeclarationKind, str]] = set()
        self._schemas: dict[int, SchemaState] = {}
        self._operations: dict[int, OperationState] = {}
        self._capabilities: dict[int, QueryCapabilities] = {}
        for app in state.root_applications:
            self._register(app.identity, "application", app.name)
        for group in state.groups:
            self._register(group.identity, "group", group.name)
        for item in state.declarations:
            if item.kind != _registry_kind(item.registry):
                raise AuthoringValidationError(
                    f"{item.group}.{item.name} has kind {item.kind}; expected {item.registry}"
                )
            self._register(item.identity, item.kind, f"{item.group}.{item.name}")
            key = id(item.identity)
            decl = item.state
            if isinstance(decl, SchemaState):
                self._schemas[key] = decl
                self._capabilities[key] = QueryCapabilities((), False, False, True)
            elif isinstance(decl, OperationState):
                self._operations[key] = decl
            elif isinstance(decl, StringPropertyState):
                self._capabilities[key] = QueryCapabilities(STRING_OPERATORS, True, True, False)
            elif isinstance(decl, NumberPropertyState):
                self._capabilities[key] = QueryCapabilities(NUMBER_OPERATORS, True, False, False)
            elif isinstance(decl, BooleanPropertyState):
                self._capabilities[key] = QueryCapabilities(BASE_OPERATORS, True, False, False)
            elif isinstance(decl, TemporalPropertyState):
                self._capabilities[key] = QueryCapabilities(TEMPORAL_OPERATORS, True, False, False)
            elif isinstance(decl, EnumPropertyState):
                ordered = decl.ordered is True
                self._capabilities[key] = QueryCapabilities(
                    TEMPORAL_OPERATORS if ordered else BASE_OPERATORS, ordered, False, False
                )
            elif isinstance(decl, LiteralPropertyState):
                self._capabilities[key] = QueryCapabilities(
                    ("equal", "not-equal"), False, False, False
                )
            elif isinstance(decl, CompositePropertyState):
                self._capabilities[key] = QueryCapabilities((), False, False, True)

    def _register(self, identity: DeclarationIdentity, kind: DeclarationKind, name: str) -> None:
        prior = self._identities.get(id(identity))
        if prior is not None:
            raise AuthoringValidationError(
                f"declaration registered as both {prior.kind} {prior.name} and {kind} {name}"
            )
        if (kind, name) in self._names:
            raise AuthoringValidationError(f"duplicate canonical {kind} identity: {name}")
        self._names.add((kind, name))
        self._identities[id(identity)] = _Registered(kind, name)

    def resolve(self, ref: DeclRef) -> str:
        found = self._identities.get(id(ref.identity))
        if found is None:
            raise AuthoringValidationError(f"unregistered {ref.kind} declaration reference")
        if found.kind != ref.kind:
            raise AuthoringValidationError(
                f"reference expected {ref.kind}, resolved {found.kind} {found.name}"
            )
        return found.name

    def pointer(self, ref: DeclRef) -> str:
        return f"{_ROOTS[ref.kind]}{_token(self.resolve(ref))}"

    def schema(self, ref: DeclRef) -> SchemaState:
        name = self.resolve(ref)
        found = self._schemas.get(id(ref.identity))
        if found is None:
            raise AuthoringValidationError(f"schema {name} is missing from the author state")
        return found

    def operation(self, ref: DeclRef) -> OperationState:
        name = self.resolve(ref)
        found = self._operations.get(id(ref.identity))
        if found is None:
            raise AuthoringValidationError(f"operation {name} is missing from the author state")
        return found

    def query_capabilities(self, field: SchemaFieldState) -> QueryCapabilities:
        base = _NONE if field.ref is None else self._capabilities.get(id(field.ref.identity), _NONE)
        operators = set(base.operators)
        if field.nullable:
            operators.update(NULLABLE_OPERATORS)
        if field.optional:
            operators.update(OPTIONAL_OPERATORS)
        if field.array is not None:
            operators.update(ARRAY_OPERATORS)
        return QueryCapabilities(
            tuple(sorted(operators)), base.sortable, base.searchable, base.nested
        )


def _registry_kind(registry: RegistryName) -> DeclarationKind:
    from dryv.author.modules.composition.composition import REGISTRY_KINDS

    return REGISTRY_KINDS[registry]
