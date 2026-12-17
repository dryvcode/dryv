"""Structured software state: schemas, fields, storage, projections, sources, relations."""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping, Sequence
from copy import copy
from dataclasses import replace
from typing import Literal, NotRequired, TypedDict

from dryv.author.contracts import (
    PROPERTY_KINDS,
    ArrayTypeState,
    CanonicalValue,
    ChangeBindingState,
    CompositeFieldState,
    DeclRef,
    DeferredRelationState,
    FieldArrayState,
    FieldFindState,
    FieldKind,
    FieldPolicyState,
    FieldSourceBindingState,
    FieldSourceState,
    GeneratedColumnState,
    GeometryDimensions,
    GeometryShape,
    GeometryState,
    IndexMethod,
    LengthState,
    NoteLabel,
    NoteState,
    NullableTypeState,
    OperationPortRefState,
    ProjectionSelectionState,
    ProjectionUsageState,
    QueryResultSourceState,
    ReferenceResolverState,
    ReferenceTypeState,
    RelatedState,
    RelationState,
    SchemaFacetsState,
    SchemaFieldRefState,
    SchemaFieldState,
    SchemaInvariantState,
    SchemaRole,
    SchemaState,
    SourceFieldInputState,
    SourceValueInputState,
    StorageConstraintState,
    StorageHookState,
    StorageIndexState,
    StorageLookupState,
    StoragePartitioningState,
    StorageState,
    StorageViewState,
    StoreReferenceState,
    TypeExpressionState,
)
from dryv.author.modules.foundation.core import (
    AuthoringError,
    Declaration,
    MetadataMixin,
    Ref,
    SchemaRef,
    as_decl_ref,
    normalize_tags,
    require_text,
)
from dryv.author.modules.foundation.properties import (
    VALUE_KINDS,
    PropertyDeclaration,
    TypeParameter,
    array_state,
)


class Intrinsic:
    """A direct ``unknown`` or ``dynamic`` field target."""

    def __init__(self, kind: Literal["unknown", "dynamic"]) -> None:
        self.kind: Literal["unknown", "dynamic"] = kind


def unknown() -> Intrinsic:
    return Intrinsic("unknown")


def dynamic() -> Intrinsic:
    return Intrinsic("dynamic")


def geometry(
    *,
    shape: GeometryShape,
    srid: int,
    dimensions: GeometryDimensions = "xy",
    geography: bool = False,
) -> GeometryState:
    if type(srid) is not int or not 0 <= srid <= 998999:
        raise AuthoringError("geometry SRID must be an integer between 0 and 998999")
    return GeometryState(
        shape=shape,
        srid=srid,
        dimensions=None if dimensions == "xy" else dimensions,
        geography=True if geography else None,
    )


FieldTarget = (
    Ref | PropertyDeclaration | Callable[[], Ref] | Intrinsic | GeometryState | TypeParameter
)
Lazy = Callable[[], SchemaFieldRefState]


class FieldSource:
    """Where values for one schema field can be obtained."""

    def __init__(
        self,
        purpose: Literal["value", "resolve", "options"],
        output: OperationPortRefState,
        inputs: Mapping[int, SourceInputValue | SourceInputField] | None = None,
    ) -> None:
        self._purpose: Literal["value", "resolve", "options"] = purpose
        self._output = output
        self._inputs = dict(inputs or {})

    def to_state(self) -> FieldSourceState:
        operation = self._output.operation
        bindings = tuple(
            FieldSourceBindingState(
                target=OperationPortRefState(operation, "input", index),
                source=value.to_state(),
            )
            for index, value in sorted(self._inputs.items())
        )
        return FieldSourceState(purpose=self._purpose, output=self._output, inputs=bindings or None)


class SourceInputValue:
    def to_state(self) -> SourceValueInputState:
        return SourceValueInputState()


class SourceInputField:
    def __init__(self, resolve: Lazy) -> None:
        self._resolve = resolve

    def to_state(self) -> SourceFieldInputState:
        return SourceFieldInputState(self._resolve())


class _SourceApi:
    """``source.value(...)``, ``source.resolve(...)``, ``source.options(...)``."""

    @staticmethod
    def value(
        output: OperationPortRefState,
        inputs: Mapping[int, SourceInputValue | SourceInputField] | None = None,
    ) -> FieldSource:
        return FieldSource("value", output, inputs)

    @staticmethod
    def resolve(
        output: OperationPortRefState,
        inputs: Mapping[int, SourceInputValue | SourceInputField] | None = None,
    ) -> FieldSource:
        return FieldSource("resolve", output, inputs)

    @staticmethod
    def options(
        output: OperationPortRefState,
        inputs: Mapping[int, SourceInputValue | SourceInputField] | None = None,
    ) -> FieldSource:
        return FieldSource("options", output, inputs)

    @staticmethod
    def this_value() -> SourceInputValue:
        return SourceInputValue()

    @staticmethod
    def field(resolve: Lazy) -> SourceInputField:
        return SourceInputField(resolve)


source = _SourceApi()


class _RelationApi:
    one_to_one = "one-to-one"
    one_to_many = "one-to-many"
    many_to_one = "many-to-one"
    many_to_many = "many-to-many"
    restrict = "restrict"
    cascade = "cascade"
    detach = "detach"
    reset = "reset"


relation = _RelationApi()


class FieldSpec(MetadataMixin):
    """Contextual use of a property, schema, or intrinsic inside a schema or composite."""

    def __init__(self, target: FieldTarget) -> None:
        self._target = target
        self._expression_sources: tuple[SchemaFieldRefState, ...] = ()
        self._description: str | None = None
        self._renamed_from: str | None = None
        self._optional = False
        self._nullable = False
        self._array: FieldArrayState | None = None
        self._default: CanonicalValue | DeclRef = None
        self._has_default = False
        self._generated: GeneratedColumnState | None = None
        self._mutation: Literal["fixed", "system", "context", "transition"] | None = None
        self._find: FieldFindState | None = None
        self._sensitive = False
        self._cursor = False
        self._filename = False
        self._mediatype = False
        self._hidden = False
        self._copied_from: Callable[[], SchemaFieldRefState] | None = None
        self._policy: FieldPolicyState | None = None
        self._relation: Callable[[], RelationState] | None = None
        self._related: Callable[[], RelatedState] | None = None
        self._deferred_relation: DeferredRelationState | None = None
        self._sources: dict[str, FieldSource] | None = None
        self._tags: tuple[str, ...] = ()
        self._roles: tuple[str, ...] = ()
        self._explanations: list[NoteState] = []
        # The schema and field name this spec was written for; copies keep it.
        self._origin: tuple[type, str] | None = None

    def description(self, value: str) -> FieldSpec:
        self._description = require_text(value, "field description")
        return self

    def renamed_from(self, value: str) -> FieldSpec:
        """The name this field had before, so that storage keeps its data."""

        self._renamed_from = require_text(value, "previous field name")
        return self

    def copied_from(self, source: Callable[[], SchemaFieldRefState]) -> FieldSpec:
        """A new spec that records the field it was copied from."""

        result = copy(self)
        result._explanations = list(self._explanations)
        result._copied_from = source
        return result

    def required(self) -> FieldSpec:
        self._optional = False
        return self

    def optional(self) -> FieldSpec:
        self._optional = True
        return self

    def maybe(self) -> FieldSpec:
        self._optional = True
        self._nullable = True
        return self

    def nullable(self) -> FieldSpec:
        self._nullable = True
        return self

    def array(
        self, exact: int | None = None, *, min: int | None = None, max: int | None = None
    ) -> FieldSpec:
        self._array = array_state(exact, min, max)
        return self

    def default(self, value: CanonicalValue | Ref) -> FieldSpec:
        self._default = (
            as_decl_ref(value, frozenset({"expression"}), "field default")
            if isinstance(value, Ref)
            else value
        )
        self._has_default = True
        return self

    def system(self) -> FieldSpec:
        self._mutation = "system"
        return self

    def hidden(self) -> FieldSpec:
        """Left out of every derived read shape. Author-only: it never reaches the contract."""
        self._hidden = True
        return self

    def fixed(self) -> FieldSpec:
        self._mutation = "fixed"
        return self

    def context(self) -> FieldSpec:
        self._mutation = "context"
        return self

    def transition(self) -> FieldSpec:
        self._mutation = "transition"
        return self

    def find(
        self,
        *,
        filter: Sequence[str] | Literal["*"] | None = None,
        sort: bool = False,
        search: bool = False,
        allow_nested: bool = False,
        select: Literal["default", "optional", "never"] | None = None,
    ) -> FieldSpec:
        operators: tuple[str, ...] | Literal["*"] | None
        if filter is None:
            operators = None
        elif isinstance(filter, str) and filter == "*":
            operators = "*"
        else:
            operators = tuple(item.replace("_", "-") for item in filter)
            if len(set(operators)) != len(operators):
                raise AuthoringError("find filter operators must be unique")
        if select is not None and select not in {"default", "optional", "never"}:
            raise AuthoringError("find selection must be default, optional or never")
        if operators is None and not (sort or search or allow_nested or select is not None):
            raise AuthoringError("find requires at least one enabled capability")
        self._find = FieldFindState(
            filter=operators,
            sort=True if sort else None,
            search=True if search else None,
            allow_nested=True if allow_nested else None,
            select=select,
        )
        return self

    def cursor(self) -> FieldSpec:
        """The page cursor: the optional string the next page is asked for with."""
        self._cursor = True
        return self

    def filename(self) -> FieldSpec:
        """The name the caller sees for the file this schema carries."""
        self._filename = True
        return self

    def mediatype(self) -> FieldSpec:
        """The content type of the file this schema carries."""
        self._mediatype = True
        return self

    def sensitive(self) -> FieldSpec:
        self._sensitive = True
        return self

    def policy(self, *, read: Ref | None = None, write: Ref | None = None) -> FieldSpec:
        if read is None and write is None:
            raise AuthoringError("field policy requires read or write")
        policy = frozenset({"policy"})
        self._policy = FieldPolicyState(
            read=None if read is None else as_decl_ref(read, policy, "read policy"),
            write=None if write is None else as_decl_ref(write, policy, "write policy"),
        )
        return self

    def relation(
        self,
        *,
        target: Lazy,
        cardinality: str,
        on_delete: str | None = None,
        on_update: str | None = None,
        enforcement: Literal["foreign-key", "reference"] = "foreign-key",
        resolver: ReferenceResolverState | None = None,
        description: str | None = None,
    ) -> FieldSpec:
        self._relation = lambda: RelationState(
            description=description,
            target=target(),
            cardinality=cardinality,
            on_delete=on_delete,
            on_update=on_update,
            enforcement=enforcement,
            resolver=resolver,
        )
        return self

    def related(
        self, *, via: Lazy, inverse: Lazy | None = None, cardinality: str | None = None
    ) -> FieldSpec:
        self._related = lambda: RelatedState(
            via=via(),
            inverse=None if inverse is None else inverse(),
            cardinality=cardinality,
        )
        return self

    def deferred_relation(self, target: str, *, reason: str) -> FieldSpec:
        if not re.fullmatch(r"[A-Za-z0-9_.]+\.[A-Za-z0-9_]+", target):
            raise AuthoringError("Deferred relation target must name a schema field")
        self._deferred_relation = DeferredRelationState(
            target=target, reason=require_text(reason, "deferred relation reason")
        )
        return self

    def sources(self, values: Mapping[str, FieldSource]) -> FieldSpec:
        if not values:
            raise AuthoringError("field sources must not be empty")
        self._sources = dict(values)
        return self

    def tags(self, *values: str) -> FieldSpec:
        if not values:
            raise AuthoringError("field tags requires at least one tag")
        self._tags = normalize_tags((*self._tags, *values), "field tags")
        return self

    def roles(self, *values: str) -> FieldSpec:
        if not values:
            raise AuthoringError("field roles requires at least one role")
        self._roles = normalize_tags(
            (*self._roles, *(str(value) for value in values)), "field roles"
        )
        return self

    def notes(self, kind: NoteLabel, text: str) -> FieldSpec:
        self._explanations.append(NoteState(kind, require_text(text, "field explanation")))
        return self

    def generated(self, expression: Ref) -> FieldSpec:
        """A stored value computed from other columns by the database."""

        self._generated = GeneratedColumnState(
            expression=as_decl_ref(expression, frozenset({"expression"}), "generated column")
        )
        return self

    def is_optional(self) -> bool:
        return self._optional

    def _target_state(self) -> tuple[FieldKind, DeclRef | None]:
        target = self._target
        if isinstance(target, GeometryState):
            return "geometry", None
        if isinstance(target, Intrinsic):
            return target.kind, None
        if isinstance(target, TypeParameter):
            raise AuthoringError("generic parameter fields are only valid inside generic bodies")
        if callable(target) and not isinstance(target, (Ref, Declaration)):
            ref = as_decl_ref(target(), frozenset({"schema"}), "lazy schema field")
            return "schema", ref
        ref = as_decl_ref(target, VALUE_KINDS, "field target")
        return ("schema" if ref.kind == "schema" else "property"), ref

    def to_state(self) -> SchemaFieldState:
        if (
            sum(
                value is not None
                for value in (self._relation, self._related, self._deferred_relation)
            )
            > 1
        ):
            raise AuthoringError("A field cannot combine relation, related and deferred relation")
        if self._relation is not None and self._related is not None:
            raise AuthoringError("a field cannot define both relation and related")
        kind, ref = self._target_state()
        return SchemaFieldState(
            description=self._description,
            renamed_from=self._renamed_from,
            kind=kind,
            ref=ref,
            geometry=self._target if isinstance(self._target, GeometryState) else None,
            tags=self._tags or None,
            roles=self._roles or None,
            notes=tuple(self._explanations) or None,
            optional=True if self._optional else None,
            nullable=True if self._nullable else None,
            array=self._array,
            default=self._default,
            default_present=self._has_default,
            generated=self._generated,
            mutation=self._mutation,
            find=self._find,
            sensitive=True if self._sensitive else None,
            cursor=True if self._cursor else None,
            filename=True if self._filename else None,
            mediatype=True if self._mediatype else None,
            copied_from=None if self._copied_from is None else self._copied_from(),
            policy=self._policy,
            relation=None if self._relation is None else self._relation(),
            related=None if self._related is None else self._related(),
            deferred_relation=self._deferred_relation,
            sources=None
            if self._sources is None
            else {name: value.to_state() for name, value in sorted(self._sources.items())},
        )

    def composite_state(self) -> CompositeFieldState:
        if self._description is not None:
            raise AuthoringError("field descriptions require a schema field")
        if (
            self._generated is not None
            or self._renamed_from is not None
            or self._has_default
            or self._mutation is not None
            or self._find is not None
            or self._sensitive
            or self._cursor
            or self._filename
            or self._mediatype
            or self._policy is not None
            or self._relation is not None
            or self._related is not None
            or self._deferred_relation is not None
            or self._sources is not None
        ):
            raise AuthoringError(
                "composite fields may only define shape usage and semantic metadata"
            )
        if self._roles:
            raise AuthoringError("a composite field takes no roles; give them to the schema field")
        kind, ref = self._target_state()
        return CompositeFieldState(
            kind=kind,
            ref=ref,
            geometry=self._target if isinstance(self._target, GeometryState) else None,
            tags=self._tags or None,
            notes=tuple(self._explanations) or None,
            optional=True if self._optional else None,
            nullable=True if self._nullable else None,
            array=self._array,
        )

    def inline_type(self) -> TypeExpressionState:
        target = self._target
        if isinstance(target, (Intrinsic, GeometryState)) or (
            callable(target) and not isinstance(target, (Ref, Declaration))
        ):
            raise AuthoringError("intrinsic and lazy targets cannot appear in type expressions")
        value: TypeExpressionState
        if isinstance(target, TypeParameter):
            value = target.type_state()
        else:
            value = ReferenceTypeState(as_decl_ref(target, VALUE_KINDS, "field target"))
        if self._array is not None:
            length = (
                None
                if self._array.min is None and self._array.max is None
                else LengthState(min=self._array.min, max=self._array.max)
            )
            value = ArrayTypeState(value, length)
        if self._nullable:
            value = NullableTypeState(value)
        return value


def field(target: FieldTarget) -> FieldSpec:
    """Use a property, schema, lazy schema, intrinsic, or type parameter as a field."""

    return FieldSpec(target)


class StorageIndexInput(TypedDict):
    nulls_not_distinct: NotRequired[Literal[True]]
    description: NotRequired[str]
    fields: Sequence[str]
    name: NotRequired[str]
    unique: NotRequired[bool]
    where: NotRequired[Ref | Declaration]
    method: NotRequired[IndexMethod]
    operator_class: NotRequired[str]
    text_search: NotRequired[str]


class StorageFacet:
    """Portable persistence requirements for a Schema."""

    def __init__(self, name: str | None = None) -> None:
        self._name = None if name is None else require_text(name, "storage name")
        self._kind: Literal["persistent", "volatile"] = "persistent"
        self._hooks: list[StorageHookState] = []
        self._constraints: list[StorageConstraintState] = []
        self._partitioning: StoragePartitioningState | None = None
        self._namespace: str | None = None
        self._renamed_from: str | None = None
        self._store: StoreReferenceState | None = None
        self._primary_key: tuple[str, ...] | None = None
        self._indexes: list[StorageIndexState] = []
        self._lookups: list[StorageLookupState] = []

    def hook(
        self,
        name: str,
        *,
        event: Literal["insert", "update", "delete"],
        timing: Literal["before", "after", "after-commit"],
        coverage: Literal["managed-writes", "all-writes"],
        operation: Ref,
        inputs: Mapping[str, ChangeBindingState],
    ) -> StorageFacet:
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", name) or any(
            hook.name == name for hook in self._hooks
        ):
            raise AuthoringError("Hook names must be unique portable identifiers")
        unavailable = "previous" if event == "insert" else "current" if event == "delete" else None
        if any(binding.source == unavailable for binding in inputs.values()):
            raise AuthoringError("Hook binding reads an unavailable change row")
        self._hooks.append(
            StorageHookState(
                name=name,
                event=event,
                timing=timing,
                coverage=coverage,
                operation=as_decl_ref(operation, frozenset({"operation"}), "storage hook"),
                inputs=inputs,
            )
        )
        return self

    def namespace(self, value: str) -> StorageFacet:
        """Logical storage namespace, such as a database schema. Defaults from the group."""

        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", value):
            raise AuthoringError(
                "storage namespace must start with a letter and use letters, digits or _"
            )
        self._namespace = value
        return self

    def renamed_from(self, value: str) -> StorageFacet:
        """The table name this storage had before, so that its rows move with it."""

        self._renamed_from = require_text(value, "previous storage name")
        return self

    def store(self, name: str) -> StorageFacet:
        self._store = StoreReferenceState(ref=f"#/stores/{require_text(name, 'store name')}")
        return self

    def partitioning(self, value: StoragePartitioningState) -> StorageFacet:
        self._partitioning = value
        return self

    def kind(self, value: Literal["persistent", "volatile"]) -> StorageFacet:
        self._kind = value
        return self

    def primary_key(self, *fields: str) -> StorageFacet:
        if not fields:
            raise AuthoringError("primary key requires at least one field")
        self._primary_key = tuple(fields)
        return self

    def lookups(self, *values: StorageLookupState) -> StorageFacet:
        """How records are looked up; intent only, a pack chooses the index or sort key."""
        for value in values:
            if not value.by:
                raise AuthoringError("a storage lookup needs at least one field to look up by")
            if any(item in value.by for item in value.order):
                raise AuthoringError("a lookup orders by fields other than those it looks up by")
            self._lookups.append(value)
        return self

    def indexes(self, *values: StorageIndexInput) -> StorageFacet:
        for value in values:
            fields = value.get("fields")
            if not isinstance(fields, (list, tuple)) or not fields:
                raise AuthoringError("storage index requires fields")
            if value.get("nulls_not_distinct") and not value.get("unique"):
                raise AuthoringError("nulls_not_distinct requires a unique index")
            name = value.get("name")
            method = value.get("method")
            where = value.get("where")
            if where is not None and not isinstance(where, (Ref, Declaration)):
                raise AuthoringError("index predicate requires a registered expression")
            where_ref = (
                None
                if where is None
                else as_decl_ref(where, frozenset({"expression"}), "index predicate")
            )
            operator_class = value.get("operator_class")
            text_search = value.get("text_search")
            for label, text in (("operator class", operator_class), ("text search", text_search)):
                if text is not None and not re.fullmatch(r"[a-z][a-z0-9_]*", str(text)):
                    raise AuthoringError(f"index {label} must be a lowercase identifier")
            if text_search is not None and (
                method not in ("gin", "gist")
                or len(fields) != 1
                or value.get("unique")
                or operator_class is not None
            ):
                raise AuthoringError(
                    "a full-text index needs method gin or gist, one field, no unique flag "
                    "and no operator class"
                )
            self._indexes.append(
                StorageIndexState(
                    description=value.get("description"),
                    fields=tuple(str(item) for item in fields),
                    unique=True if value.get("unique") else None,
                    nulls_not_distinct=value.get("nulls_not_distinct"),
                    name=None if name is None else str(name),
                    where=where_ref,
                    method=None if method == "btree" else method,
                    operator_class=None if operator_class is None else str(operator_class),
                    text_search=None if text_search is None else str(text_search),
                )
            )
        return self

    def _add_constraint(self, value: StorageConstraintState) -> StorageFacet:
        if value.description is not None:
            value = replace(
                value, description=require_text(value.description, "constraint description")
            )
        if any(item.name == value.name for item in self._constraints):
            raise AuthoringError(f"duplicate storage constraint name: {value.name}")
        self._constraints.append(value)
        return self

    def references(
        self,
        name: str,
        *,
        fields: Sequence[str],
        target: Ref | Declaration,
        target_fields: Sequence[str],
        description: str | None = None,
    ) -> StorageFacet:
        return self._add_constraint(
            StorageConstraintState(
                name=require_text(name, "constraint name"),
                kind="references",
                fields=tuple(fields),
                target=as_decl_ref(target, frozenset({"schema"}), "reference target"),
                target_fields=tuple(target_fields),
                description=description,
            )
        )

    def same_as(
        self, name: str, *, field: str, match: Sequence[str], description: str | None = None
    ) -> StorageFacet:
        return self._add_constraint(
            StorageConstraintState(
                name=require_text(name, "constraint name"),
                kind="same-as",
                field=field,
                match=tuple(match),
                description=description,
            )
        )

    def acyclic(self, name: str, *, field: str, description: str | None = None) -> StorageFacet:
        return self._add_constraint(
            StorageConstraintState(
                name=require_text(name, "constraint name"),
                kind="acyclic",
                field=field,
                description=description,
            )
        )

    def no_overlap(
        self,
        name: str,
        *,
        start: str,
        end: str,
        scope: Sequence[str] = (),
        description: str | None = None,
        where: Ref | Declaration | None = None,
    ) -> StorageFacet:
        return self._add_constraint(
            StorageConstraintState(
                name=require_text(name, "constraint name"),
                kind="no-overlap",
                start=start,
                end=end,
                scope=tuple(scope),
                description=description,
                where=None
                if where is None
                else as_decl_ref(where, frozenset({"expression"}), "constraint predicate"),
            )
        )

    def describe_constraint(self, name: str, description: str) -> StorageFacet:
        for position, item in enumerate(self._constraints):
            if item.name == name:
                self._constraints[position] = replace(
                    item, description=require_text(description, "constraint description")
                )
                return self
        raise AuthoringError(f"unknown storage constraint: {name}")

    def nulls_not_distinct(self) -> StorageFacet:
        if not self._indexes or not self._indexes[-1].unique:
            raise AuthoringError("nulls_not_distinct must follow a unique index")
        self._indexes[-1] = replace(self._indexes[-1], nulls_not_distinct=True)
        return self

    def using(self, method: IndexMethod) -> StorageFacet:
        """Select the access method for the last index."""

        if not self._indexes:
            raise AuthoringError("using must follow an index declaration")
        self._indexes[-1] = replace(self._indexes[-1], method=None if method == "btree" else method)
        return self

    def to_state(self) -> StorageState:
        return StorageState(
            hooks=tuple(self._hooks),
            constraints=tuple(self._constraints) or None,
            partitioning=self._partitioning,
            name=self._name,
            renamed_from=self._renamed_from,
            namespace=self._namespace,
            store=self._store,
            kind=self._kind,
            primary_key=self._primary_key,
            indexes=tuple(self._indexes) or None,
            lookups=tuple(self._lookups) or None,
        )


def storage(name: str | None = None) -> StorageFacet:
    return StorageFacet(name)


class Projection:
    """A purpose-driven projection over another Schema, resolved by the compiler."""

    def __init__(self, source: Ref) -> None:
        self._source = as_decl_ref(source, frozenset({"schema"}), "projection source")
        self._purpose: Literal["read", "create", "edit", "find", "custom"] | None = None
        self._policies: tuple[DeclRef, ...] | None = None
        self._pick: tuple[str, ...] | None = None
        self._omit: tuple[str, ...] | None = None
        self._rename: dict[str, str] = {}
        self._also: dict[str, tuple[str, ...]] = {}
        self._usage: dict[str, ProjectionUsageState] = {}

    def purpose(self, value: Literal["read", "create", "edit", "find", "custom"]) -> Projection:
        self._purpose = value
        return self

    def read(self) -> Projection:
        return self.purpose("read")

    def create(self) -> Projection:
        return self.purpose("create")

    def edit(self) -> Projection:
        return self.purpose("edit")

    def find(self) -> Projection:
        return self.purpose("find")

    def custom(self) -> Projection:
        return self.purpose("custom")

    def policies(self, *values: Ref) -> Projection:
        self._policies = tuple(
            as_decl_ref(v, frozenset({"policy"}), "projection policy") for v in values
        )
        return self

    def pick(self, *fields: str) -> Projection:
        self._pick = tuple(fields)
        return self

    def omit(self, *fields: str) -> Projection:
        self._omit = tuple(fields)
        return self

    def rename(self, values: Mapping[str, str]) -> Projection:
        self._rename = dict(values)
        return self

    def also(self, values: Mapping[str, Sequence[str]]) -> Projection:
        """More output names for a picked field: `also({"title": ("title_contains",)})`."""
        self._also = {name: tuple(outputs) for name, outputs in values.items()}
        return self

    def usage(
        self,
        field: str,
        *,
        optional: bool | None = None,
        nullable: bool | None = None,
        array: Literal[False] | FieldArrayState | None = None,
    ) -> Projection:
        self._usage[field] = ProjectionUsageState(optional=optional, nullable=nullable, array=array)
        return self

    def to_state(self) -> ProjectionSelectionState:
        if self._purpose is None:
            raise ValueError("projection purpose must be selected explicitly")
        return ProjectionSelectionState(
            source=self._source,
            purpose=self._purpose,
            policies=self._policies,
            pick=self._pick,
            omit=self._omit,
            rename=dict(self._rename),
            also=dict(self._also),
            usage=dict(self._usage),
        )


def projection(source: Ref) -> Projection:
    return Projection(source)


class StorageViewInput(TypedDict):
    lifecycle: NotRequired[Literal["migrations", "objects"]]
    query: Ref
    namespace: NotRequired[str]
    materialized: NotRequired[bool]


class SchemaDeclaration(Declaration, MetadataMixin):
    def __init__(self, fields: Mapping[str, FieldSpec]) -> None:
        super().__init__("schema")
        self._fields = dict(fields)
        self._role: SchemaRole | None = None
        self._description: str | None = None
        self._abstract = False
        self._extends: DeclRef | None = None
        self._projection: Projection | None = None
        self._views: dict[str, StorageViewState] = {}
        self._from_query: QueryResultSourceState | None = None
        self._facets: SchemaFacetsState | None = None
        self._examples: tuple[CanonicalValue, ...] | None = None
        self._invariants: list[SchemaInvariantState] = []
        self._tags: tuple[str, ...] = ()
        self._roles: tuple[str, ...] = ()
        self._explanations: list[NoteState] = []

    def as_ref(self) -> SchemaRef:
        if self._group is None:
            raise AuthoringError("Schema must be registered on a Group before calling as_ref()")
        return SchemaRef(self)

    def description(self, value: str) -> SchemaDeclaration:
        self._description = require_text(value, "schema description")
        return self

    def abstract(self, value: bool = True) -> SchemaDeclaration:
        self._abstract = value
        return self

    def extends(self, parent: SchemaRef | SchemaDeclaration) -> SchemaDeclaration:
        self._extends = as_decl_ref(parent, frozenset({"schema"}), "schema extends")
        return self

    def projection(self, value: Projection) -> SchemaDeclaration:
        self._projection = value
        return self

    def facets(self, *, storage: StorageFacet | None = None) -> SchemaDeclaration:
        self._facets = SchemaFacetsState(storage=None if storage is None else storage.to_state())
        return self

    def examples(self, *values: CanonicalValue) -> SchemaDeclaration:
        self._examples = tuple(values)
        return self

    def invariant(
        self, name: str, rule: Ref, *, message: str | None = None, description: str | None = None
    ) -> SchemaDeclaration:
        """A rule every valid value satisfies; read fields with ``expression.context("value", ...)``."""

        invariant_name = require_text(name, "invariant name")
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9]*", invariant_name):
            raise AuthoringError(
                f"invariant name {invariant_name!r} must be alphanumeric and start with a letter"
            )
        if any(item.name == invariant_name for item in self._invariants):
            raise AuthoringError(f"duplicate invariant {invariant_name!r}")
        self._invariants.append(
            SchemaInvariantState(
                name=invariant_name,
                description=None
                if description is None
                else require_text(description, "invariant description"),
                rule=as_decl_ref(rule, frozenset({"expression"}), "invariant rule"),
                message=None if message is None else require_text(message, "invariant message"),
            )
        )
        return self

    def views(self, values: Mapping[str, StorageViewInput]) -> SchemaDeclaration:
        for name, view in values.items():
            if name in self._views:
                raise AuthoringError(f"duplicate schema view {name!r}")
            self._views[name] = StorageViewState(
                lifecycle=view.get("lifecycle", "migrations"),
                query=as_decl_ref(view["query"], frozenset({"query"}), "schema view"),
                namespace=view.get("namespace"),
                materialized=True if view.get("materialized") else None,
            )
        return self

    def add(self, fields: Mapping[str, FieldSpec]) -> SchemaDeclaration:
        overlap = set(fields) & set(self._fields)
        if overlap:
            raise AuthoringError(f"schema already defines fields: {', '.join(sorted(overlap))}")
        self._fields.update(fields)
        return self

    def role(self, value: SchemaRole) -> SchemaDeclaration:
        self._role = value
        return self

    def to_state(self) -> SchemaState:
        return SchemaState(
            role=self._role,
            fields={name: spec.to_state() for name, spec in self._fields.items()},
            group=self._owner_group(),
            feature=self._owner_feature(),
            tags=self._metadata_tags(),
            roles=self._metadata_roles(),
            notes=self._metadata_explanations(),
            description=self._description,
            abstract=True if self._abstract else None,
            extends=self._extends,
            projection=None if self._projection is None else self._projection.to_state(),
            from_query=self._from_query,
            views=self._views or None,
            facets=self._facets,
            invariants=tuple(self._invariants) or None,
            examples=self._examples,
        )


def schema(fields: Mapping[str, FieldSpec] | None = None) -> SchemaDeclaration:
    return SchemaDeclaration(fields or {})


def schema_from_query(query: Ref, *selection_path: str) -> SchemaDeclaration:
    declaration = schema()
    declaration._from_query = QueryResultSourceState(
        as_decl_ref(query, frozenset({"query"}), "schema query"), selection_path
    )
    return declaration


__all__ = [
    "PROPERTY_KINDS",
    "FieldSource",
    "FieldSpec",
    "Intrinsic",
    "Projection",
    "SchemaDeclaration",
    "StorageFacet",
    "dynamic",
    "field",
    "projection",
    "relation",
    "schema",
    "source",
    "storage",
    "unknown",
]


def reference_resolver(application: Declaration, operation: Ref) -> ReferenceResolverState:
    """Connect an application-enforced reference to an explicitly provided operation."""
    return ReferenceResolverState(
        application=as_decl_ref(application, frozenset({"application"}), "resolver application"),
        operation=as_decl_ref(operation, frozenset({"operation"}), "resolver operation"),
    )


def change_binding(
    source: Literal["current", "previous", "change-id"], *path: str
) -> ChangeBindingState:
    if source == "change-id" and path:
        raise AuthoringError("Change identity cannot dereference fields")
    return ChangeBindingState(source=source, path=path)
