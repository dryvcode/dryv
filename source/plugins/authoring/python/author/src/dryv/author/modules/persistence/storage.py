"""Explicit portable storage requirements, with checked field ownership."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from copy import copy
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Any, Generic, Literal, TypeVar, cast, overload

from dryv.author.contracts import (
    DeclarationIdentity,
    IndexMethod,
    ReferenceResolverState,
    SchemaFacetsState,
    SchemaFieldRefState,
    SchemaFieldState,
    SchemaOwnerState,
    SchemaState,
    SchemaUniqueState,
    StorageConstraintState,
    StorageLookupState,
    StorageViewState,
)
from dryv.author.modules.behavior.behavior import unknown_choice
from dryv.author.modules.behavior.handles import Expression, Failure, PolicyValue, ReadHandle
from dryv.author.modules.behavior.operations import Operation
from dryv.author.modules.foundation.contexts import Context
from dryv.author.modules.foundation.core import AuthoringError, as_decl_ref, require_text
from dryv.author.modules.persistence.change import HookBinding
from dryv.author.modules.persistence.partition import Partitioning
from dryv.author.modules.persistence.stores import Store, reference
from dryv.author.modules.schema.fields import (
    Field,
    FieldInfo,
    FieldInspection,
    Schema,
    declaration,
    fields_of,
    local_fields,
    schema_ref,
)
from dryv.author.modules.schema.schemas import StorageFacet, StorageIndexInput
from dryv.author.modules.schema.schemas import storage as _storage

if TYPE_CHECKING:
    from dryv.author.modules.composition.app import App as App
    from dryv.author.modules.composition.app import ProvidedOperation as ProvidedOperation

T = TypeVar("T")
P = TypeVar("P")
Q = TypeVar("Q")


@dataclass(frozen=True)
class Resolver:
    application: App
    operation: ProvidedOperation

    def state(self) -> ReferenceResolverState:
        if self.operation.ref is None:
            raise AuthoringError("Resolver operation must be registered")
        return ReferenceResolverState(
            application=self.application._reference(), operation=self.operation.ref.ref()
        )


@dataclass(frozen=True)
class Relation:
    source: FieldInfo
    target: FieldInfo
    cardinality: Literal["many-to-one", "one-to-one", "one-to-many", "many-to-many"] = "many-to-one"
    enforcement: Literal["foreign-key", "reference"] = "foreign-key"
    resolver: Resolver | None = None
    on_delete: Literal["restrict", "cascade", "detach", "reset"] | None = None
    on_update: Literal["restrict", "cascade", "detach", "reset"] | None = None
    description: str | None = None


@overload
def relation(
    source: Field[T],
    target: Field[T],
    *,
    cardinality: Literal[
        "many-to-one", "one-to-one", "one-to-many", "many-to-many"
    ] = "many-to-one",
    enforcement: Literal["foreign-key", "reference"] = "foreign-key",
    resolver: Resolver | None = None,
    on_delete: Literal["restrict", "cascade", "detach", "reset"] | None = None,
    on_update: Literal["restrict", "cascade", "detach", "reset"] | None = None,
    description: str | None = None,
) -> Relation: ...


@overload
def relation(
    source: Field[T | None],
    target: Field[T],
    *,
    cardinality: Literal[
        "many-to-one", "one-to-one", "one-to-many", "many-to-many"
    ] = "many-to-one",
    enforcement: Literal["foreign-key", "reference"] = "foreign-key",
    resolver: Resolver | None = None,
    on_delete: Literal["restrict", "cascade", "detach", "reset"] | None = None,
    on_update: Literal["restrict", "cascade", "detach", "reset"] | None = None,
    description: str | None = None,
) -> Relation: ...


def relation(
    source: FieldInfo,
    target: FieldInfo,
    *,
    cardinality: Literal[
        "many-to-one", "one-to-one", "one-to-many", "many-to-many"
    ] = "many-to-one",
    enforcement: Literal["foreign-key", "reference"] = "foreign-key",
    resolver: Resolver | None = None,
    on_delete: Literal["restrict", "cascade", "detach", "reset"] | None = None,
    on_update: Literal["restrict", "cascade", "detach", "reset"] | None = None,
    description: str | None = None,
) -> Relation:
    if enforcement == "foreign-key" and resolver is not None:
        raise AuthoringError("Resolvers require reference enforcement")
    return Relation(
        source, target, cardinality, enforcement, resolver, on_delete, on_update, description
    )


@dataclass(frozen=True)
class PendingReference:
    name: str
    through: FieldInfo
    pairs: tuple[tuple[FieldInfo, FieldInfo], ...]
    position: int
    description: str | None = None


class Storage:
    @dataclass(frozen=True)
    class View:
        """A named query-backed storage object, independent of physical table storage."""

        name: str
        query: ReadHandle
        lifecycle: Literal["migrations", "objects"] = "migrations"
        namespace: str | None = None
        materialized: bool = False

        def __post_init__(self) -> None:
            if not self.name.strip():
                raise AuthoringError("Storage view name must not be blank")
            if not isinstance(self.query, ReadHandle):
                raise AuthoringError("Storage view requires a registered read")
            if self.lifecycle not in ("migrations", "objects"):
                raise AuthoringError("Storage view lifecycle must be migrations or objects")
            if self.namespace is not None and not self.namespace.strip():
                raise AuthoringError("Storage view namespace must not be blank")

    def __init__(
        self,
        name: str | None = None,
        *,
        store: Store | None = None,
        identity: tuple[FieldInfo, ...] | None = None,
        unique: tuple[tuple[FieldInfo, ...], ...] = (),
        indexes: tuple[tuple[FieldInfo, ...], ...] = (),
    ) -> None:
        """A table name and, optionally, its keys in one call.

        Fields written in a class body have no owner yet, so `identity`, `unique` and `indexes`
        are resolved on the finished schema; `identity` is the ordered primary key, each entry
        of `unique` one unique index and each entry of `indexes` one ordinary index.
        """
        self.raw: StorageFacet = _storage(name)
        self.store = store
        self.owner: type[Schema] | None = None
        self.pending: list[PendingReference] = []
        self._keys = identity
        self._unique = unique
        self._indexes = indexes
        self._resolved = False

    def resolve(self, schema: type[Schema]) -> Storage:
        """Apply the keys given to the constructor to the finished schema, once."""
        if self._resolved:
            return self
        groups = [
            *(() if self._keys is None else (("identity", self._keys),)),
            *(("unique", item) for item in self._unique),
            *(("index", item) for item in self._indexes),
        ]
        for kind, fields in groups:
            if not fields or not isinstance(fields, tuple):
                raise AuthoringError(f"Storage {kind} lists at least one field in a tuple")
            for item in fields:
                if getattr(item, "owner", None) is None:
                    raise AuthoringError(
                        f"Storage {kind} names a field that belongs to no schema; "
                        "write fields of the schema declaring the storage"
                    )
                if item.owner is not schema and item.owner not in schema.__mro__:
                    raise AuthoringError(f"Storage {kind} names a field of another schema")
            names = tuple(item.name for item in fields)
            if len(set(names)) != len(names):
                raise AuthoringError(f"Storage {kind} repeats a field")
        if groups:
            if self.owner is not None and self.owner not in schema.__mro__:
                raise AuthoringError("Storage facet belongs to a different schema")
            # The concrete table owns the key, even when its first field is inherited.
            self.owner = schema
        for kind, fields in groups:
            if kind == "identity":
                self.identity(*fields)
            elif kind == "unique":
                self.unique(*fields)
            else:
                self.index(*fields)
        self._resolved = True
        return self

    def _names(self, fields: tuple[FieldInfo, ...]) -> tuple[str, ...]:
        for item in fields:
            item.reference()
            if self.owner is None:
                self.owner = item.owner
            if self.owner is None or item.owner not in self.owner.__mro__:
                raise AuthoringError("Storage fields must belong to the same schema")
        return tuple(item.name for item in fields)

    def identity(self, *fields: FieldInfo) -> Storage:
        """Persisted-record identity, mapped to the existing canonical primary_key contract."""
        self.raw.primary_key(*self._names(fields))
        return self

    def primary_key(self, *fields: FieldInfo) -> Storage:
        """Existing facade spelling; shares the identity implementation."""
        return self.identity(*fields)

    def unique(self, *fields: FieldInfo) -> Storage:
        self.raw.indexes({"fields": self._names(fields), "unique": True})
        return self

    @overload
    def references(
        self, name: str, *, fields: tuple[FieldInfo, ...], target: tuple[FieldInfo, ...]
    ) -> Storage: ...

    @overload
    def references(
        self,
        name: str,
        *,
        through: FieldInfo,
        match: tuple[FieldInfo, FieldInfo] | tuple[tuple[FieldInfo, FieldInfo], ...],
    ) -> Storage: ...

    def references(
        self,
        name: str,
        *,
        fields: tuple[FieldInfo, ...] | None = None,
        target: tuple[FieldInfo, ...] | None = None,
        through: FieldInfo | None = None,
        match: tuple[FieldInfo, FieldInfo] | tuple[tuple[FieldInfo, FieldInfo], ...] | None = None,
    ) -> Storage:
        """Declare explicit tuples, or reuse a relation with additional storage matches."""
        if through is not None:
            if fields is not None or target is not None or not match:
                raise AuthoringError("Use through/match or fields/target exclusively")
            pairs: tuple[tuple[FieldInfo, FieldInfo], ...]
            if not isinstance(match[0], tuple):
                if len(match) != 2 or isinstance(match[1], tuple):
                    raise AuthoringError("match requires source/target field pairs")
                pairs = ((match[0], match[1]),)
            else:
                nested: list[tuple[FieldInfo, FieldInfo]] = []
                for pair in match:
                    if not isinstance(pair, tuple) or len(pair) != 2:
                        raise AuthoringError("match requires source/target field pairs")
                    nested.append(pair)
                pairs = tuple(nested)
            self._names((through, *(left for left, _ in pairs)))
            for _, right in pairs:
                right.reference()
            if not name.strip():
                raise AuthoringError("constraint name must not be blank")
            position = len(self.raw.to_state().constraints or ()) + len(self.pending)
            self.pending.append(PendingReference(name, through, pairs, position))
            return self
        if match is not None or fields is None or target is None:
            raise AuthoringError("Use through/match or fields/target exclusively")
        return self._references(name, fields=fields, target=target)

    def _references(
        self, name: str, *, fields: tuple[FieldInfo, ...], target: tuple[FieldInfo, ...]
    ) -> Storage:

        if not fields or len(fields) != len(target):
            raise AuthoringError("References require equal, non-empty field tuples")
        owner = target[0].owner
        if owner is None or any(item.owner is not owner for item in target):
            raise AuthoringError("Reference target fields must belong to one schema")
        for item in target:
            item.reference()
        local_names = self._names(fields)
        target_names = tuple(item.name for item in target)
        if len(set(local_names)) != len(local_names) or len(set(target_names)) != len(target_names):
            raise AuthoringError("Reference field tuples cannot contain duplicate fields")
        self.raw.references(
            name, fields=local_names, target=schema_ref(owner), target_fields=target_names
        )
        return self

    def hook(
        self,
        name: str,
        operation: Operation[P, Q],
        *bindings: HookBinding,
        event: Literal["insert", "update", "delete"],
        timing: Literal["before", "after", "after-commit"],
        coverage: Literal["managed-writes", "all-writes"],
    ) -> Storage:
        if any(binding.target.port.operation != operation.raw.ref() for binding in bindings):
            raise AuthoringError("Storage hook binding belongs to another operation")
        names = [binding.target.field.name for binding in bindings]
        if len(set(names)) != len(names):
            raise AuthoringError("Duplicate storage hook input binding")
        self._names(
            tuple(binding.value.field for binding in bindings if binding.value.field is not None)
        )
        self.raw.hook(
            name,
            event=event,
            timing=timing,
            coverage=coverage,
            operation=operation.reference(),
            inputs={binding.target.field.name: binding.value.state() for binding in bindings},
        )
        return self

    def describe(self, name: str, description: str) -> Storage:
        for position, item in enumerate(self.pending):
            if item.name == name:
                self.pending[position] = replace(
                    item, description=require_text(description, "constraint description")
                )
                return self
        self.raw.describe_constraint(name, description)
        return self

    def namespace(self, value: str) -> Storage:
        self.raw.namespace(value)
        return self

    def renamed_from(self, value: str) -> Storage:
        self.raw.renamed_from(value)
        return self

    def kind(self, value: Literal["persistent", "volatile"]) -> Storage:
        self.raw.kind(value)
        return self

    def index(
        self,
        *fields: FieldInfo,
        name: str | None = None,
        unique: bool = False,
        where: Expression[Context] | None = None,
        method: IndexMethod = "btree",
        description: str | None = None,
        operator_class: str | None = None,
        text_search: str | None = None,
        nulls_not_distinct: bool = False,
    ) -> Storage:
        specification: StorageIndexInput = {
            "fields": self._names(fields),
            "unique": unique,
            "method": method,
        }
        if name is not None:
            specification["name"] = name
        if description is not None:
            specification["description"] = description
        if where is not None:
            specification["where"] = where.ref
        if operator_class is not None:
            specification["operator_class"] = operator_class
        if text_search is not None:
            specification["text_search"] = text_search
        if nulls_not_distinct:
            specification["nulls_not_distinct"] = True
        self.raw.indexes(specification)
        return self

    def lookup(
        self,
        *,
        by: FieldInfo | tuple[FieldInfo, ...],
        order: FieldInfo | tuple[FieldInfo, ...] = (),
        description: str | None = None,
    ) -> Storage:
        """Say how records are looked up: filtered by `by`, returned in `order`.

        Intent only. A pack chooses the index, sort key or partition. A read of this Schema that
        filters by none of its keys, indexes or lookups gets a warning.
        """
        fields = by if isinstance(by, tuple) else (by,)
        ordering = order if isinstance(order, tuple) else (order,)
        self.raw.lookups(
            StorageLookupState(
                by=self._names(fields), order=self._names(ordering), description=description
            )
        )
        return self

    def partitioning(self, value: Partitioning) -> Storage:
        if self.owner is None:
            self.owner = value.owner
        self.raw.partitioning(value.state(self.owner))
        return self

    def no_overlap(
        self,
        name: str,
        *,
        start: FieldInfo,
        end: FieldInfo,
        scope: tuple[FieldInfo, ...] = (),
        where: Expression[Context] | None = None,
        description: str | None = None,
    ) -> Storage:
        names = self._names((start, end, *scope))
        self.raw.no_overlap(
            name,
            start=names[0],
            end=names[1],
            scope=names[2:],
            where=None if where is None else where.ref,
            description=description,
        )
        return self

    def nulls_not_distinct(self) -> Storage:
        self.raw.nulls_not_distinct()
        return self

    def using(self, method: IndexMethod) -> Storage:
        self.raw.using(method)
        return self

    def same(self, name: str, *, through: FieldInfo, match: tuple[FieldInfo, ...]) -> Storage:
        """Require matching values through a declared self relation; validated at capture."""
        if not match:
            raise AuthoringError("same requires at least one match field")
        names = self._names((through, *match))
        self.raw.same_as(name, field=names[0], match=names[1:])
        return self

    def same_as(self, name: str, *, field: FieldInfo, match: tuple[FieldInfo, ...]) -> Storage:
        """Existing facade spelling; shares the self-relation constraint implementation."""
        return self.same(name, through=field, match=match)

    def acyclic(self, name: str, *, field: FieldInfo) -> Storage:
        self.raw.acyclic(name, field=self._names((field,))[0])
        return self


_OwnerValue = TypeVar("_OwnerValue")


@dataclass(frozen=True)
class Owner(Generic[_OwnerValue]):
    """Who a record belongs to: the field, and the policy value that must match it."""

    field: FieldInfo
    # None when `field` is a relation to an owned schema, which says whose the record is.
    value: PolicyValue[_OwnerValue] | None = None


@dataclass(frozen=True, init=False)
class Unique:
    """No two records share these fields; a repeat fails with the named failure."""

    fields: tuple[FieldInfo, ...]
    failure: Failure
    when: Expression[Context] | None

    def __init__(
        self, *fields: FieldInfo, failure: Failure, when: Expression[Context] | None = None
    ) -> None:
        if not fields:
            raise AuthoringError("A unique rule names at least one field")
        object.__setattr__(self, "fields", fields)
        object.__setattr__(self, "failure", failure)
        object.__setattr__(self, "when", when)


@dataclass(frozen=True, kw_only=True)
class SchemaFacets:
    """Schema attachments; storage lowers to facets, views to canonical Schema.views."""

    storage: Storage | None = None
    views: tuple[Storage.View, ...] = ()
    # A pair means exactly one of the two fields is set on each record.
    owner: Owner[Any] | tuple[Owner[Any], Owner[Any]] | None = None
    unknown_properties: Literal["reject", "strip", "keep"] | None = None
    unique: tuple[Unique, ...] = ()
    # The nullable instant that marks a record deleted; declare it once on a base schema.
    soft_delete: FieldInfo | None = None


def _owner_word(value: object) -> Owner[Any] | tuple[Owner[Any], Owner[Any]]:
    items = value if isinstance(value, tuple) else (value,)
    owners = tuple(
        item if isinstance(item, Owner) else Owner(item)
        for item in items
        if isinstance(item, (Owner, Field))
    )
    if len(owners) != len(items) or not 1 <= len(owners) <= 2:
        raise AuthoringError(
            "owner is a field, an Owner(field, policy value), or two of them in a tuple"
        )
    if len(owners) == 1:
        return owners[0]
    return (owners[0], owners[1])


def _with_class_words(schema: type[Schema], facets: SchemaFacets) -> SchemaFacets:
    """The class words `owner`, `soft_delete`, `unknown` and `rules()` join the facets."""
    # A field written under the same name is a field, not a word: `owner = Field(UserId)`.
    words = {
        name: value
        for name, value in vars(schema).items()
        if not (isinstance(value, Field) and value.name == name)
    }
    changes: dict[str, Any] = {}
    if "owner" in words:
        if facets.owner is not None:
            raise AuthoringError("owner is written on the class and in facets(); write it once")
        changes["owner"] = _owner_word(words["owner"])
    if "soft_delete" in words:
        if facets.soft_delete is not None:
            raise AuthoringError(
                "soft_delete is written on the class and in facets(); write it once"
            )
        if not isinstance(words["soft_delete"], Field):
            raise AuthoringError("soft_delete is a field: soft_delete = archived_at")
        changes["soft_delete"] = words["soft_delete"]
    if "unknown" in words:
        if facets.unknown_properties is not None:
            raise AuthoringError("unknown is written on the class and in facets(); write it once")
        changes["unknown_properties"] = unknown_choice(cast("Any", words["unknown"]))
    if "rules" in words:
        written = schema.rules()  # type: ignore[attr-defined]
        if not all(isinstance(item, Unique) for item in written):
            raise AuthoringError("rules() returns Unique(...) rules")
        changes["unique"] = (*facets.unique, *written)
    return replace(facets, **changes) if changes else facets


def lower_schema(
    schema: type[Schema],
    state: SchemaState,
    pending: dict[DeclarationIdentity, tuple[PendingReference, ...]],
) -> SchemaState:
    """Evaluate local hooks once into new snapshot state; registered declarations stay untouched."""
    allowed = {
        declaration(base).identity
        for base in schema.__mro__
        if base is not Schema and issubclass(base, Schema)
    }
    for field in local_fields(schema).values():
        if any(
            source.schema.identity not in allowed
            for source in FieldInspection.expression_sources(field.spec)
        ):
            raise AuthoringError("Generated expression source belongs to a different schema")
    facets = schema_facets(schema)
    facets = _with_class_words(schema, facets)
    views = dict(state.views or {})
    for view in facets.views:
        if view.name in views:
            raise AuthoringError(f"Duplicate storage view {view.name!r}")
        views[view.name] = StorageViewState(
            query=view.query.ref.ref(),
            lifecycle=view.lifecycle,
            namespace=view.namespace,
            materialized=True if view.materialized else None,
        )
    storage = facets.storage
    if storage is not None:
        pending[declaration(schema).identity] = tuple(storage.pending)
    if storage is not None and storage.owner is not None and storage.owner is not schema:
        raise AuthoringError("Storage facet belongs to a different schema")
    fields = dict(state.fields)
    owned = None
    if facets.owner is not None:
        declared = facets.owner if isinstance(facets.owner, tuple) else (facets.owner,)
        entries: list[SchemaOwnerState] = []
        for entry in declared:
            target = entry.field.reference()
            if target.field not in fields:
                raise AuthoringError("The owner field must belong to the schema declaring it")
            value = entry.value
            entries.append(
                SchemaOwnerState(field=target.field)
                if value is None
                else SchemaOwnerState(
                    field=target.field,
                    policy=as_decl_ref(value.policy.ref, frozenset({"policy"}), "owner policy"),
                    name=value.slot.name,
                )
            )
        owned = tuple(entries)
    rules: list[SchemaUniqueState] = []
    for rule in facets.unique:
        names = tuple(item.reference().field for item in rule.fields)
        if not set(names) <= fields.keys():
            raise AuthoringError("Unique fields must belong to the schema declaring the rule")
        rules.append(
            SchemaUniqueState(
                fields=names,
                when=None
                if rule.when is None
                else as_decl_ref(rule.when.ref, frozenset({"expression"}), "unique condition"),
                failure=as_decl_ref(rule.failure.ref, frozenset({"failure"}), "unique failure"),
            )
        )
    marker = None
    if facets.soft_delete is not None:
        marker = facets.soft_delete.reference().field
        # The field may be one a base schema declares, named through this schema or the base.
        owner = facets.soft_delete.owner
        if owner is None or owner not in schema.__mro__ or marker not in fields_of(schema):
            raise AuthoringError("The deletion marker must belong to the schema declaring it")
    relations = schema.relations() if "relations" in vars(schema) else ()
    for item in relations:
        if item.source.owner is not schema:
            raise AuthoringError("Relation source belongs to a different schema")
        if item.source.name not in fields:
            raise AuthoringError("Inherited field relations cannot be redefined")
        spec = item.source.spec
        related = (
            copy(spec)
            .relation(
                target=resolve_target(item.target),
                cardinality=item.cardinality,
                enforcement=item.enforcement,
                resolver=None if item.resolver is None else item.resolver.state(),
                on_delete=item.on_delete,
                on_update=item.on_update,
                description=item.description,
            )
            .to_state()
        )
        fields[item.source.name] = replace(fields[item.source.name], relation=related.relation)
    storage_state = None if storage is None else storage.raw.to_state()
    if storage is not None and storage.store is not None and storage_state is not None:
        storage_state = replace(storage_state, store=reference(storage.store, state.group))
    return replace(
        state,
        owner=owned,
        unique=tuple(rules) or None,
        soft_delete=marker,
        unknown_properties=facets.unknown_properties,
        fields=fields,
        facets=None if storage is None else SchemaFacetsState(storage=storage_state),
        views=views or None,
    )


def complete_storage(
    schemas: Mapping[DeclarationIdentity, type[Schema]],
    states: Mapping[DeclarationIdentity, SchemaState],
    pending: Mapping[DeclarationIdentity, tuple[PendingReference, ...]],
) -> dict[DeclarationIdentity, SchemaState]:
    """Complete fresh lowered states in ancestry order without executing hooks again."""
    completed = dict(states)
    for identity, schema in sorted(schemas.items(), key=lambda item: len(item[1].__mro__)):
        state = completed[identity]
        effective: dict[str, SchemaFieldState] = {}
        inherited_identity = False
        for ancestor in reversed(schema.__mro__):
            if ancestor is Schema or not issubclass(ancestor, Schema):
                continue
            ancestor_state = completed.get(declaration(ancestor).identity)
            if ancestor_state is None:
                raise AuthoringError("Schema parent registration is not reachable from this app")
            effective.update(ancestor_state.fields)
            if ancestor is not schema and ancestor_state.facets is not None:
                storage = ancestor_state.facets.storage
                inherited_identity |= storage is not None and storage.primary_key is not None
        facets = state.facets
        storage = None if facets is None else facets.storage
        if facets is None or storage is None:
            continue
        constraints = list(storage.constraints or ())
        for item in pending.get(identity, ()):
            field = effective.get(item.through.name)
            rel = None if field is None else field.relation
            if rel is None:
                raise AuthoringError("references through requires a declared relation")
            target_identity = rel.target.schema.identity
            target_schema = schemas.get(target_identity)
            if target_schema is None:
                raise AuthoringError("Reference target registration is not reachable")
            for _, right in item.pairs:
                if right.owner is not target_schema:
                    raise AuthoringError("Match target must belong to the relation target")
            source_names = (item.through.name, *(left.name for left, _ in item.pairs))
            target_names = (rel.target.field, *(right.name for _, right in item.pairs))
            if len(set(source_names)) != len(source_names) or len(set(target_names)) != len(
                target_names
            ):
                raise AuthoringError("Reference field tuples cannot contain duplicate fields")
            constraints.insert(
                item.position,
                StorageConstraintState(
                    name=item.name,
                    kind="references",
                    fields=source_names,
                    target=rel.target.schema,
                    target_fields=target_names,
                    description=item.description,
                ),
            )
        if pending.get(identity):
            if len({item.name for item in constraints}) != len(constraints):
                raise AuthoringError("Duplicate storage constraint name")
            storage = replace(storage, constraints=tuple(constraints))
            facets = replace(facets, storage=storage)
            state = replace(state, facets=facets)
            completed[identity] = state
        for constraint in storage.constraints or ():
            if constraint.kind != "same-as":
                continue
            through = effective.get(constraint.field or "")
            relation = None if through is None else through.relation
            if relation is None or relation.target.schema.identity != identity:
                raise AuthoringError(
                    "same requires a declared self relation; use references for cross-schema targets"
                )
            if relation.target.field not in effective or any(
                name not in effective for name in constraint.match
            ):
                raise AuthoringError("same target and match fields must resolve on the schema")
        if (
            state.abstract
            or storage.name is None
            or storage.primary_key is not None
            or inherited_identity
        ):
            continue
        candidates = [
            name
            for name in ("id", "_id")
            if (field := effective.get(name)) is not None
            and field.kind == "property"
            and field.ref is not None
            and field.array is None
            and not field.nullable
            and not field.optional
        ]
        if len(candidates) > 1:
            raise AuthoringError(
                f"Schema {schema.__name__} has ambiguous automatic identity candidates id and _id; "
                "choose Storage.identity(...) explicitly"
            )
        if candidates:
            completed[identity] = replace(
                state,
                facets=replace(facets, storage=replace(storage, primary_key=tuple(candidates))),
            )
    return completed


def resolve_target(field: FieldInfo) -> Callable[[], SchemaFieldRefState]:
    def resolve() -> SchemaFieldRefState:
        return field.reference()

    return resolve


def require_facets(value: object, schema: type[Schema] | None = None) -> SchemaFacets:
    """`SchemaFacets`, or a bare `Storage` standing for `SchemaFacets(storage=...)`."""
    if isinstance(value, Storage):
        if schema is not None:
            value.resolve(schema)
        return SchemaFacets(storage=value)
    if not isinstance(value, SchemaFacets):
        raise AuthoringError("Schema facets() must return SchemaFacets or Storage")
    if schema is not None and value.storage is not None:
        value.storage.resolve(schema)
    return value


def schema_facets(schema: type[Schema]) -> SchemaFacets:
    """The facets a schema writes: a `facets()` method, or `facets = Storage(...)` in the body."""
    if "facets" not in vars(schema):
        return SchemaFacets()
    written = vars(schema)["facets"]
    if isinstance(written, (Storage, SchemaFacets)):
        return require_facets(written, schema)
    if not isinstance(written, (classmethod, staticmethod)):
        raise AuthoringError("facets must be a Storage, SchemaFacets or a facets() class method")
    return require_facets(written.__get__(None, schema)(), schema)
