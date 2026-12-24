"""Typed group authoring construction."""

from __future__ import annotations

import builtins
import re
from collections.abc import Callable
from typing import TYPE_CHECKING, Any, Literal, Self, TypeVar, cast, overload

if TYPE_CHECKING:
    from dryv.author.modules.composition.app import App
    from dryv.author.modules.composition.facets import HttpScope
    from dryv.author.modules.interface.facets import Rpc

from dryv.author.contracts import DeclarationIdentity, EventDelivery, RegistryName, TrustedKeyState
from dryv.author.contracts.foundation.metadata import KindChoice, Note
from dryv.author.contracts.foundation.vocabulary import (
    Isolation,
    ProjectionPurpose,
    SchemaRole,
    require_choice,
)
from dryv.author.modules.behavior.behavior import (
    DurationInput,
    UnknownProperties,
    _duration,
    add_rate_limit,
    event_delivery,
    rate_limit_state,
    retry_state,
    scope_rpc,
    unknown_choice,
)
from dryv.author.modules.behavior.behavior import failure as _failure
from dryv.author.modules.behavior.events import Event
from dryv.author.modules.behavior.handles import (
    Calculation,
    Computation,
    Expression,
    Failure,
    ObjectComputation,
    Policy,
    ReadHandle,
    TransactionHandle,
)
from dryv.author.modules.behavior.operations import (
    InputField,
    NamedOperation,
    Operation,
    OutputPort,
)
from dryv.author.modules.behavior.policies import AuthoredPolicy
from dryv.author.modules.behavior.stream import Stream
from dryv.author.modules.behavior.workflow_steps import Flow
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
from dryv.author.modules.foundation.core import AuthoringError, Declaration, OperationRef, Ref
from dryv.author.modules.foundation.enum_registration import (
    EnumBuilder,
    EnumDecorator,
    EnumRule,
    bind_enum,
    require_unregistered_enum,
)
from dryv.author.modules.foundation.metadata import explanation_kind
from dryv.author.modules.foundation.property import Property, RuleProperty
from dryv.author.modules.foundation.types import Generic, TypeInfo, definition
from dryv.author.modules.foundation.types import Parameter as TypeParameter
from dryv.author.modules.foundation.values import E, PropertyCopy, PropertyInfo, PropertySpec
from dryv.author.modules.interaction.themes import Theme
from dryv.author.modules.interaction.views import Surface, View
from dryv.author.modules.persistence.inline_reads import bind_inline_read, read_of
from dryv.author.modules.persistence.mutation import (
    FailureProfile,
)
from dryv.author.modules.persistence.reads import Member
from dryv.author.modules.persistence.reads import Read as read
from dryv.author.modules.persistence.stores import GroupFacets, StorageScope, Store
from dryv.author.modules.persistence.transaction import (
    Transaction,
    build_transaction,
)
from dryv.author.modules.persistence.transaction_values import Result
from dryv.author.modules.schema.capabilities import FieldTemplate
from dryv.author.modules.schema.condition import define_conditions
from dryv.author.modules.schema.derivation import derive_projection
from dryv.author.modules.schema.fields import (
    Field,
    FieldInfo,
    Input,
    ProjectionSchema,
    Schema,
    fields_of,
    register_schema,
    schema_ref,
)
from dryv.author.modules.schema.metadata import SchemaExample, SchemaMetadata
from dryv.author.modules.schema.projection import Projection
from dryv.author.modules.schema.query_result import query_selection_path
from dryv.author.modules.schema.schemas import projection as _projection
from dryv.author.modules.schema.schemas import schema as _schema
from dryv.author.modules.schema.spread import spread

T = TypeVar("T")

S = TypeVar("S", bound=Schema)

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
# An abstract operation base registered once is the parent of an operation in any group.
_SHARED_BASES: dict[tuple[str, type], Ref] = {}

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
        "binds",
        "owns",
        "missing",
        "custom",
        "paging",
        "role",
        "scope",
        "limit",
        "once",
        "retry",
        "confirm",
        "writes",
    }
)


def _with_streams(members: tuple[Any, ...]) -> tuple[type[Schema], list[str]]:
    """An input list with `Stream(Keys)` in it: the others spread, each stream one named field.

    The field takes its name from the schema (`Keys` is `keys`); the result stays a flat input.
    """
    plain = tuple(item for item in members if not isinstance(item, Stream))
    fields: dict[str, Field[Any]] = {}
    if plain:
        flat = plain[0] if len(plain) == 1 else spread(*plain)
        fields.update(
            {
                name: Field.project(cast("Field[Any]", item))
                for name, item in fields_of(flat).items()
            }
        )
    names: list[str] = []
    for item in members:
        if not isinstance(item, Stream):
            continue
        value = item.value
        if not (isinstance(value, type) and issubclass(value, Schema)):
            raise AuthoringError("Stream(...) on an input takes a schema class")
        name = declarative.snake(value.__name__)
        if name in fields:
            raise AuthoringError(f"the streamed input {name!r} repeats another input field")
        fields[name] = Field(value)
        names.append(name)
    return cast("type[Schema]", type("StreamedInput", (Input,), fields)), names


def _many(value: Any) -> tuple[Any, ...]:
    return tuple(value) if isinstance(value, (tuple, list)) else (value,)


def _rows(value: Any) -> tuple[Any, ...]:
    """One entry, or a list of them; a tuple that starts with a non-tuple is one entry."""
    if isinstance(value, list) or (
        isinstance(value, tuple) and value and isinstance(value[0], (tuple, list))
    ):
        return tuple(value)
    return (value,)


def _port(built: Operation[Any, Any], value: Any) -> Any:
    """An input of the operation named by a schema field or by an input handle."""
    return value if isinstance(value, InputField) else built.input.field(value)


def _read_bindings(handle: Any, read: Any, value: Any) -> tuple[Any, ...]:
    """`binds = (Params.id, ACCOUNT)`, `(Params.id, SignedIn, Actor.account)` or a list of rows."""
    from dryv.author.modules.persistence.bindings import binding_row

    if value is None:
        return ()
    rows = list(value) if isinstance(value, list) else [value]
    if rows and not isinstance(rows[0], (tuple, list)):
        rows = [tuple(rows)]
    return tuple(binding_row(row) for row in rows)


def _custom_effects(built: Operation[Any, Any], value: Any) -> None:
    """`custom = True` is a handwritten body that reads and writes; name the effects to narrow it."""
    names = {"reads", "writes", "external"}
    chosen = names if value is True else set(value)
    if not chosen <= names:
        raise AuthoringError("custom is True or a tuple of 'reads', 'writes' and 'external'")
    built.effects(reads="reads" in chosen, writes="writes" in chosen, external="external" in chosen)


def _operation_behavior(built: Operation[Any, Any], words: dict[str, Any]) -> None:
    """The class words that set one behavior each: role, scope, limit, once, retry, confirm, writes."""
    if "role" in words:
        built.role(words["role"])
    for binding in _rows(words["scope"]) if "scope" in words else ():
        if isinstance(binding, tuple) and len(binding) == 2:
            from dryv.author.modules.behavior.handles import PolicyValue

            if isinstance(binding[1], PolicyValue):
                built.scope(binding[0], binding[1])
                continue
        if not isinstance(binding, tuple) or len(binding) != 3:
            raise AuthoringError(
                "scope = (Field, Policy, slot) ties a record field to a policy value"
            )
        built.scope(*binding)
    for item in _rows(words["limit"]) if "limit" in words else ():
        if not isinstance(item, tuple) or len(item) != 3:
            raise AuthoringError(
                "limit = (count, window seconds, key): the key is an input or a trusted value"
            )
        count, window, key = item
        built.rate_limit(
            limit=count,
            window=window,
            key=key if isinstance(key, TrustedKeyState) else _port(built, key),
        )
    if "once" in words:
        once = words["once"]
        if once is not False:
            built.idempotent_by(
                "client",
                boundary="caller",
                retention=seconds_of_day() if once is True else _seconds(once),
            )
    if "retry" in words:
        retry = words["retry"]
        attempts, backoff = retry if isinstance(retry, tuple) else (retry, None)
        built.retry(max_attempts=attempts, backoff=backoff)
    if "confirm" in words:
        ports: list[Any] = []
        for item in (
            tuple(words["confirm"])
            if isinstance(words["confirm"], (list, tuple))
            else (words["confirm"],)
        ):
            if isinstance(item, type) and issubclass(item, Schema):
                ports.extend(built.input.field(field) for field in fields_of(item).values())
            else:
                ports.append(_port(built, item))
        built.confirm(*ports)
    if "writes" in words:
        built.mutation(_derived_write(built, words["writes"]))


def _derived_write(built: Operation[Any, Any], write: Any) -> Any:
    """A write with no assignments takes them from the input fields named like the schema's fields.

    `create` sets each such field; `update` selects by the identity fields and sets the others;
    `delete` and `soft-delete` select by the identity.
    """
    from dryv.author.modules.persistence.mutation import MutationField, assign, from_input
    from dryv.author.modules.schema.derivation import identity_names

    state = write.raw.to_state()
    if state.select or state.assignments:
        return write
    schema = write.schema
    given = built.input.named()
    columns = fields_of(schema)
    identity = identity_names(schema) if state.kind != "create" else ()

    def pairs(names: Any) -> tuple[MutationField, ...]:
        return tuple(
            assign(cast("Field[Any]", columns[name]), from_input(given[name]))
            for name in names
            if name in given
        )

    chosen = [name for name in columns if name in given]
    if state.kind == "create":
        write.set(*pairs(chosen))
    else:
        write.select(*pairs(identity))
        if state.kind == "update":
            write.set(*pairs(name for name in chosen if name not in identity))
    return write


def seconds_of_day() -> int:
    """The default time a repeated request is remembered: one day."""
    return 24 * 60 * 60


def _described(spec: PropertySpec[T], holder: type) -> PropertySpec[T]:
    """Add the docstring, `tags`, `roles` and `notes` a property class wrote to its rule.

    The docstring replaces a description on the rule; tags, roles and notes add up.
    """
    text = declarative.docstring(holder)
    if text is not None:
        spec = spec.description(text)
    declared = spec.declaration
    tags = _class_words(holder, "tags")
    if tags:
        spec = spec.tags(*dict.fromkeys((*declared._tags, *(str(item) for item in tags))))
    roles = _class_words(holder, "roles")
    if roles:
        spec = spec.roles(*dict.fromkeys((*declared._roles, *(str(item) for item in roles))))
    for note in _class_words(holder, "notes"):
        spec = spec.notes(note.kind, note.text)
    return spec


_SCHEMA_WORDS = frozenset({"tags", "notes", "owner", "soft_delete", "unknown"})


def _reject_dropped_words(schema: type) -> None:
    """A plain value on a schema class that no word reads would be lost without a trace."""
    dropped = sorted(
        name
        for name, value in vars(schema).items()
        if not name.startswith("_")
        and name not in _SCHEMA_WORDS
        and isinstance(value, (str, int, float, tuple, list, dict, set, frozenset))
    )
    templates = [name for name, value in vars(schema).items() if isinstance(value, FieldTemplate)]
    if templates:
        raise AuthoringError(
            f"Schema {schema.__name__} holds an unbound field template ({', '.join(templates)}); "
            "call it with a property: title = template(Name)"
        )
    if dropped:
        raise AuthoringError(
            f"Schema {schema.__name__} does not read {', '.join(dropped)}; a schema class takes "
            "fields, tags, notes, owner, soft_delete, unknown and rules(); its role is "
            "written @group.schema(role=...)"
        )


def _class_words(schema: type, word: str) -> tuple[Any, ...]:
    """`tags = ("content",)` and `notes = [Note(...)]` written on a schema class."""
    value = vars(schema).get(word)
    if value is None or isinstance(value, Field):
        return ()
    if not isinstance(value, (tuple, list)):
        raise AuthoringError(f"{word} is a tuple or list on a schema class")
    return tuple(value)


def _seconds(value: object) -> int:
    seconds_value = value if isinstance(value, int) else getattr(value, "seconds", None)
    if isinstance(seconds_value, bool) or not isinstance(seconds_value, int):
        raise AuthoringError("A duration is a number of seconds or seconds(), minutes(), hours()")
    return seconds_value


class SchemaRegistrar:
    """The bound `group.schema`: callable for schemas, `.projection` for projections."""

    def __init__(self, declarations: _Declarations) -> None:
        self._declarations = declarations

    def __call__(self, name: Any = None, /, **options: Any) -> Any:
        return self._declarations._register_schema(name, **options)

    @property
    def projection(self) -> Any:
        return self._declarations.projection


class _Declarations:
    @property
    def scope(self) -> Scope:
        """The shared settings of this group or feature: `docs.scope.timeout(seconds(30))`."""
        return Scope(self)

    def __init__(self, group: SourceGroup, owner: FeatureDeclaration | None = None) -> None:
        self.raw = group
        self.owner = owner
        self._registered_bases: dict[tuple[str, type], Ref] = group.registered_bases
        if owner is None and group.facade is None:
            group.facade = self

    def description(self, value: str) -> Self:
        target = self.raw if self.owner is None else self.owner
        target.description(value)
        return self

    def authenticated(self, value: bool = True) -> Self:
        """Operations in this scope require sign-in unless they or a closer scope say otherwise."""
        if not isinstance(value, bool):
            raise AuthoringError("Authentication requires a boolean")
        target = self.raw if self.owner is None else self.owner
        target.authentication_default = value
        return self

    def policies(self, *values: Policy[ContextType]) -> Self:
        """Policies every operation in this scope must pass, added to the parents' policies."""
        refs = (value.ref for value in values)
        if self.owner is None:
            self.raw.policies(*refs)
        else:
            self.owner.scope_policies(*refs)
        return self

    def timeout(self, seconds: DurationInput) -> Self:
        target = self.raw if self.owner is None else self.owner
        target.timeout_default = _duration(seconds, "operation timeout")
        return self

    def delivery(self, value: EventDelivery) -> Self:
        """How events in this scope are delivered unless they or a closer scope say otherwise."""
        target = self.raw if self.owner is None else self.owner
        target.delivery_default = event_delivery(value)
        return self

    def rpc(self, value: Rpc) -> Self:
        """Offer every operation in this scope over RPC unless it says `rpc=None`."""
        target = self.raw if self.owner is None else self.owner
        target.rpc_default = scope_rpc(value.raw)
        return self

    def retry(
        self,
        *,
        max_attempts: int,
        backoff: DurationInput | None = None,
        growth: Literal["fixed", "exponential"] | None = None,
        ceiling: DurationInput | None = None,
        deadline: Literal["attempt", "call"] | None = None,
    ) -> Self:
        target = self.raw if self.owner is None else self.owner
        target.retry_default = retry_state(
            max_attempts, backoff, growth=growth, ceiling=ceiling, deadline=deadline
        )
        return self

    def rate_limit(self, *, limit: int, window: DurationInput, key: TrustedKeyState) -> Self:
        """Add a limit to each operation in this scope.

        Limits accumulate; a narrower one replaces only the same key and window.
        """
        target = self.raw if self.owner is None else self.owner
        target.rate_limit_defaults = add_rate_limit(
            target.rate_limit_defaults, rate_limit_state(limit, window, key)
        )
        return self

    def unknown_properties(self, policy: UnknownProperties) -> Self:
        """What operations in this scope do with undeclared input properties."""
        target = self.raw if self.owner is None else self.owner
        target.unknown_default = unknown_choice(policy)
        return self

    def tags(self, *values: str) -> Self:
        target = self.raw if self.owner is None else self.owner
        target.tags(*values)
        return self

    def roles(self, *values: str) -> Self:
        target = self.raw if self.owner is None else self.owner
        target.roles(*values)
        return self

    def notes(self, kind: KindChoice, text: str) -> Self:
        target = self.raw if self.owner is None else self.owner
        target.notes(explanation_kind(kind), text)
        return self

    def _register(self, registry: RegistryName, name: str, value: Declaration) -> Ref:
        return self.raw.register(registry, name, value, self.owner)

    def generic(
        self, name: str, *, parameters: tuple[TypeParameter, ...], body: TypeInfo
    ) -> Generic:
        raw = definition(parameters, body)
        ref = self.raw.properties({name: raw}, self.owner)[name]
        self.raw.record(raw)
        return Generic(ref, parameters)

    @overload
    def property(self, name: PropertySpec[T], /) -> Callable[[type], RuleProperty[T]]: ...

    @overload
    def property(self, name: EnumBuilder | EnumRule, /) -> Callable[[type[P]], type[P]]: ...

    @overload
    def property(self, name: str, value: PropertySpec[T]) -> Property[T]: ...

    @overload
    def property(self, name: str) -> Callable[[type[P]], type[P]]: ...

    @overload
    def property(self, name: str, value: EnumBuilder) -> EnumDecorator: ...

    def property(
        self,
        name: str | PropertySpec[T] | EnumBuilder | EnumRule,
        value: PropertySpec[T] | EnumBuilder | None = None,
    ) -> Property[T] | Callable[[type[P]], type[P]] | EnumDecorator | Callable[[type], Any]:
        """Register a property by name, or by rule on a plain class: `@docs.property(rule) class Title`."""
        if not isinstance(name, str):
            rule = name
            if value is not None:
                raise AuthoringError("A property rule on a class takes no second value")
            if rule is Property.enum or isinstance(rule, EnumRule):

                def decorate_values(values: type) -> type:
                    from enum import StrEnum

                    members = {
                        key: member
                        for key, member in vars(values).items()
                        if not key.startswith("_")
                        and (key not in _META_WORDS or isinstance(member, str))
                    }
                    other = sorted(k for k, v in members.items() if not isinstance(v, str))
                    if other:
                        raise AuthoringError(
                            f"Enum class {values.__name__} takes text values only; "
                            f"{', '.join(other)} is not text"
                        )
                    if not members:
                        raise AuthoringError(
                            "An enum property lists its values as class attributes"
                        )
                    created = cast("type[Any]", StrEnum(values.__name__, members))
                    reference = self.property(
                        values.__name__, _described(Property.enum(created), values)
                    )
                    bind_enum(created, reference)
                    return created

                return decorate_values

            def decorate_rule(holder: type) -> Property[T]:
                variants = {
                    key: value
                    for key, value in vars(holder).items()
                    if isinstance(value, PropertySpec)
                }
                if isinstance(rule, PropertySpec):
                    for key, value in variants.items():
                        if not value.derives_from(rule.declaration):
                            raise AuthoringError(
                                f"{holder.__name__}.{key} is not made from the class's rule"
                            )
                if "base" in variants:
                    raise AuthoringError("A variant cannot be named base; base is the class's rule")
                unknown = sorted(
                    key
                    for key in vars(holder)
                    if not key.startswith("_") and key not in _META_WORDS and key not in variants
                )
                if unknown:
                    raise AuthoringError(
                        f"Property class {holder.__name__} takes only a docstring, tags, roles "
                        f"and notes; remove {', '.join(unknown)}"
                    )
                if not isinstance(rule, PropertySpec):
                    raise AuthoringError("A property class takes a value rule or Property.enum")
                if variants:
                    return self._property_with_variants(holder, rule, variants)
                registered = self.property(holder.__name__, _described(rule, holder))
                if not isinstance(registered, Property):
                    raise AuthoringError("A property rule registers one property")
                return registered

            return decorate_rule
        if value is not None and not isinstance(value, PropertySpec):
            if value is not Property.enum:
                raise AuthoringError(
                    "Only Property.enum is supported as a property decorator builder"
                )

            def decorate_enum(enum: type[E]) -> type[E]:
                require_unregistered_enum(enum)
                reference = self.property(name, Property.enum(enum))
                bind_enum(enum, reference)
                return enum

            return decorate_enum
        if value is None:
            from dryv.author.modules.foundation.families import register_family

            def decorate(family: type[P]) -> type[P]:
                def register(identity: str, spec: PropertySpec[object]) -> Property[object]:
                    # The class's own words describe the family's base, not its alternatives.
                    return self.property(
                        identity, _described(spec, family) if identity == name else spec
                    )

                return register_family(
                    name,
                    family,
                    register,
                    {
                        key
                        for registry, key, _, _ in self.raw.entries()
                        if registry
                        in {
                            "primitives",
                            "enums",
                            "temporal",
                            "composites",
                            "literals",
                            "unions",
                            "records",
                            "tuples",
                            "generics",
                        }
                    },
                )

            return decorate
        declaration = PropertyCopy.of(value.declaration)
        declaration.identity = DeclarationIdentity(f"dryv.{declaration.kind}")
        ref = self.raw.properties({name: declaration}, self.owner)[name]
        self.raw.record(declaration)
        return Property(ref, value._shape)

    def _property_with_variants(
        self,
        holder: type,
        rule: PropertySpec[T],
        variants: dict[str, PropertySpec[Any]],
    ) -> Property[T]:
        """Register the rule as `Name` and each variant as `Name.variant`."""
        namespace = {
            key: value
            for key, value in vars(holder).items()
            if key in _META_WORDS or key in ("__doc__", "__module__")
        }
        namespace["base"] = rule
        namespace.update(variants)
        family = type(holder.__name__, (Property,), namespace)
        self.property(holder.__name__)(family)
        return cast("Property[T]", family)

    @builtins.property
    def schema(self) -> SchemaRegistrar:
        """`@group.schema`, `@group.schema(...)` and `@group.schema.projection(Source)`."""
        return SchemaRegistrar(self)

    def _register_specialization(self, name: str, concrete: type[Schema]) -> None:
        """Register a specialization of a generic schema under its own name."""
        self._register_schema(name)(concrete)

    def _register_schema(
        self,
        name: str | type[S] | None = None,
        *,
        role: SchemaRole | None = None,
        abstract: bool = False,
        query: ReadHandle | None = None,
        selection: tuple[Member | FieldInfo, ...] = (),
        description: str | None = None,
        tags: tuple[str, ...] = (),
        notes: tuple[Note, ...] = (),
        examples: tuple[SchemaExample, ...] = (),
    ) -> Callable[[type[S]], type[S]] | type[S]:
        """Register a schema class; the name is the class name unless a string is given."""
        if isinstance(name, type):
            return self._register_schema(None)(name)
        SchemaMetadata(description, tags, notes, examples)  # a bad value fails here, not later
        if selection and query is None:
            raise AuthoringError("A schema result selection requires a registered read")
        path: tuple[str, ...] | Callable[[], tuple[str, ...]] = ()
        if query is not None:
            read_query = query

            def resolve_path() -> tuple[str, ...]:
                return query_selection_path(read_query, selection)

            path = resolve_path

        def decorate(schema: type[S]) -> type[S]:
            from dryv.author.modules.schema.generics import HOME, ORIGIN, type_params

            if type_params(schema) and ORIGIN not in vars(schema):
                if query is not None or abstract:
                    raise AuthoringError(
                        "A generic schema is a template; it takes no query or abstract"
                    )
                setattr(schema, HOME, self)
                return schema
            _reject_dropped_words(schema)
            metadata = SchemaMetadata(
                description if description is not None else declarative.docstring(schema),
                (*tags, *_class_words(schema, "tags")),
                (*notes, *_class_words(schema, "notes")),
                examples,
            )
            registered = register_schema(
                self.raw,
                name if isinstance(name, str) else schema.__name__,
                schema,
                role=role,
                abstract=abstract or declarative.is_abstract(schema),
                owner=self.owner,
                query=None if query is None else query.ref,
                selection_path=path,
            )
            metadata.apply(self.raw.schemas_by_class[registered])
            define_conditions(self, registered)
            return registered

        return decorate

    @overload
    def projection(self, name: type[Schema], /) -> Callable[[type], type[Schema]]: ...

    @overload
    def projection(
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
    def projection(
        self,
        name: str,
        value: Projection,
        *,
        description: str | None = None,
        tags: tuple[str, ...] = (),
        notes: tuple[Note, ...] = (),
        examples: tuple[SchemaExample, ...] = (),
    ) -> ProjectionSchema: ...

    def projection(
        self,
        name: str | type[Schema],
        value: Projection | None = None,
        *,
        source: type[Schema] | None = None,
        purpose: ProjectionPurpose | None = None,
        policies: tuple[Policy[ContextType], ...] = (),
        description: str | None = None,
        tags: tuple[str, ...] = (),
        notes: tuple[Note, ...] = (),
        examples: tuple[SchemaExample, ...] = (),
    ) -> Callable[..., Any] | ProjectionSchema:
        """A named projection: `@docs.projection(Draft) class DraftCreate: purpose = CREATE`."""
        if isinstance(name, type):
            owner = name

            def derive(holder: type) -> type[Schema]:
                return derive_projection(owner, holder, self.projection)

            return derive
        metadata = SchemaMetadata(description, tags, notes, examples)
        if value is not None:
            if source is not None or purpose is not None or policies:
                raise AuthoringError("Use a builder or class projection configuration")
            raw = _schema().projection(value.snapshot())
            metadata.apply(raw)
            self._register("schemas", name, raw)
            self.raw.record(raw)
            return ProjectionSchema._of(raw)
        if source is None or purpose is None:
            raise AuthoringError("Projection source and purpose are required")
        require_choice(purpose, ProjectionPurpose)

        def decorate(schema: type[S]) -> type[S]:
            fields = fields_of(schema)
            if any(
                item.source is None or item.source.owner is not source for item in fields.values()
            ):
                raise AuthoringError("Projection fields must explicitly reference its source")
            sources = {name: item.source for name, item in fields.items()}
            primary: dict[str, str] = {}
            extras: dict[str, tuple[str, ...]] = {}
            for output, original in sources.items():
                if original is None:
                    continue
                if original.name not in primary:
                    primary[original.name] = output
                elif purpose is ProjectionPurpose.FIND:
                    extras[original.name] = (*extras.get(original.name, ()), output)
                else:
                    raise AuthoringError("A projection cannot select the same source field twice")
            renamed = {origin: output for origin, output in primary.items() if origin != output}
            projection = _projection(schema_ref(source)).purpose(purpose.value)
            projection.pick(*primary).rename(renamed).also(extras)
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
            registered = register_schema(
                self.raw, name, schema, projection=projection, owner=self.owner
            )
            metadata.apply(self.raw.schemas_by_class[registered])
            return registered

        return decorate

    @overload
    def operation(self, name: str, value: Operation[P, Q]) -> Operation[P, Q]: ...

    @overload
    def operation(self, name: type[declarative.Operation], /) -> Any: ...

    @overload
    def operation(
        self,
        name: str,
        *,
        input: type[Schema]
        | ProjectionSchema
        | list[type[Schema]]
        | tuple[type[Schema], ...]
        | None = None,
        output: type[Schema] | ProjectionSchema | Property[Any] | None = None,
        requires: Policy[Any] | tuple[Policy[Any], ...] | None = None,
        failures: Failure | tuple[Failure, ...] | None = None,
        emits: Event[Any] | tuple[Event[Any], ...] | None = None,
        facets: Any = None,
    ) -> NamedOperation: ...

    def operation(
        self,
        name: str | type[declarative.Operation],
        value: Operation[P, Q] | None = None,
        *,
        input: type[Schema]
        | ProjectionSchema
        | list[type[Schema]]
        | tuple[type[Schema], ...]
        | None = None,
        output: type[Schema] | ProjectionSchema | Property[Any] | None = None,
        requires: Policy[Any] | tuple[Policy[Any], ...] | None = None,
        failures: Failure | tuple[Failure, ...] | None = None,
        emits: Event[Any] | tuple[Event[Any], ...] | None = None,
        facets: Any = None,
    ) -> Any:
        """Register an operation by name and value, or as a class: `@docs.operation class X(Operation)`."""
        if (isinstance(name, type) or value is not None) and any(
            item is not None for item in (input, output, requires, failures, emits, facets)
        ):
            raise AuthoringError("Operation settings belong to one declaration")
        if isinstance(name, type):
            if value is not None:
                raise AuthoringError("A class registers by its own name")
            return self._operation_class(name)
        if value is None:
            built = NamedOperation(Operation())
            if input is not None:
                built.input(*_many(input))
            if output is not None:
                built.output(output)
            if requires is not None:
                built.requires(*_many(requires))
            if failures is not None:
                built.fails(*_many(failures))
            if emits is not None:
                built.emits(*_many(emits))
            if facets is not None:
                built.facets(*_many(facets))
            self.operation(name, built.value)
            return built
        registered = self._register("operations", name, value.raw)
        if not isinstance(registered, OperationRef):
            raise AuthoringError("Expected an operation registration")
        value.ref = registered
        value.group = self.raw
        self.raw.record(value.raw)
        return value

    def _base_ref(self, registry: str, parent: type) -> Ref:
        """The registered reference of an abstract base; it is written as `@docs.operation` first."""
        found = self._registered_bases.get((registry, parent)) or _SHARED_BASES.get(
            (registry, parent)
        )
        if found is None:
            raise AuthoringError(
                f"{parent.__name__} must be registered before a child extends it; "
                f"write @docs.{registry[:-1]} on the base class"
            )
        return found

    def _operation_class(self, cls: type[declarative.Operation]) -> Operation[Any, Any]:
        words = declarative.declared(cls, _OPERATION_WORDS, "operation", own=True)
        parent = declarative.abstract_parent(cls)
        abstract = declarative.is_abstract(cls)
        if abstract and "reads" in words:
            raise AuthoringError(
                f"abstract operation {cls.__name__} cannot write reads; the child writes them"
            )
        if abstract and ("input" in words or "output" in words or "facets" in words):
            raise AuthoringError(
                f"abstract operation {cls.__name__} cannot write input, output or facets; "
                "the child writes them"
            )
        parent_ref = self._base_ref("operations", parent) if parent is not None else None
        input_value = words.get("input")
        streamed_inputs: list[str] = []
        if isinstance(input_value, Stream):
            input_value = (input_value,)
        if isinstance(input_value, (list, tuple)):
            members = tuple(input_value)
            if any(isinstance(item, Stream) for item in members):
                input_value, streamed_inputs = _with_streams(members)
            else:
                input_value = members[0] if len(members) == 1 else spread(*cast("Any", members))
        output_value = words.get("output")
        streamed = False
        if isinstance(output_value, Stream):
            streamed, output_value = True, output_value.value
        array = isinstance(output_value, (list, tuple))
        if isinstance(output_value, (list, tuple)):
            if len(output_value) != 1:
                raise AuthoringError(
                    "output = [Item] names one item type; write one schema for a single result"
                )
            output_value = output_value[0]
        # The overloads cover typed callers; a class word is checked when it is read.
        built: Operation[Any, Any] = cast("Any", Operation)(
            input=input_value, output=output_value, array=array
        )
        if streamed_inputs:
            ports = built.input.named()
            built.streams(*(ports[name] for name in streamed_inputs))
        if streamed:
            built.streams(built.output)
        text = declarative.docstring(cls)
        if text is not None:
            built.description(text)
        if "policies" in words and "requires" in words:
            raise AuthoringError("Write requires or policies once")
        if "policies" in words or "requires" in words:
            built.requires(*_many(words.get("requires", words.get("policies"))))
        if "failures" in words:
            built.failures(*_many(words["failures"]))
        if "emits" in words:
            built.emits(*_many(words["emits"]))
        if "on" in words:
            built.on(*words["on"])
        declarative.apply_metadata(built, words)
        if "across" in words:
            built.across(*words["across"])
        if "cache" in words:
            built.cache(ttl=_seconds(words["cache"]))
        if "cost" in words:
            built.cost(words["cost"])
        _operation_behavior(built, words)
        if "owns" in words:
            owner = words["owns"]
            if isinstance(owner, (tuple, list)):
                if len(owner) != 1:
                    raise AuthoringError("owns names one input field: owns = (Input.field,)")
                owner = owner[0]
            output = built.output
            if (
                not isinstance(owner, InputField)
                and isinstance(output, OutputPort)
                and getattr(owner, "owner", None) is output.schema
            ):
                built.raw.owns_output(owner.name)
            else:
                built.owns(_port(built, owner))
        if words.get("custom"):
            _custom_effects(built, words["custom"])
        if "timeout" in words:
            built.timeout(words["timeout"])
        if words.get("background"):
            built.background()
        if "audit" in words:
            built.audit(bool(words["audit"]))
        if "authenticated" in words:
            built.authenticated(bool(words["authenticated"]))
        if "facets" in words:
            built.facets(words["facets"])
        built.raw.base(parent_ref, abstract=abstract)
        registered = self.operation(cls.__name__, built)
        if registered.ref is not None:
            self._registered_bases[("operations", cls)] = registered.ref
            _SHARED_BASES[("operations", cls)] = registered.ref
        style = words.get("paging") or declarative.inherited_word(cls, "paging")
        if "reads" in words:
            handle, declaration = read_of(
                words["reads"], built, style, lambda item: self.read(cls.__name__, item)
            )
            bind_inline_read(
                built,
                handle,
                declaration,
                style,
                _read_bindings(handle, declaration, words.get("binds")),
                words.get("missing"),
            )
        elif "binds" in words or "missing" in words:
            if not abstract:
                raise AuthoringError(f"{cls.__name__} writes binds or missing but no reads")
        elif style is not None and not abstract:
            from dryv.author.modules.persistence.paging import operation_paging

            built.raw.paging(operation_paging(style))
        if "clears" in words:
            built.invalidates(*words["clears"])
        if abstract:
            # A base stays a class so children can extend it.
            return cast("Operation[Any, Any]", cls)
        return registered

    @overload
    def event(self, name: str, value: Event[T]) -> Event[T]: ...

    @overload
    def event(self, name: type[declarative.Event], /) -> Event[Any]: ...

    @overload
    def event(
        self,
        name: str,
        *,
        payload: type[Schema] | Property[Any] | None = None,
        delivery: EventDelivery | None = None,
    ) -> Event[Any]: ...

    def event(
        self,
        name: str | type[declarative.Event],
        value: Event[Any] | None = None,
        *,
        payload: type[Schema] | Property[Any] | None = None,
        delivery: EventDelivery | None = None,
    ) -> Event[Any]:
        """Register an event by name and value, or as a class: `@docs.event class X(Event)`."""
        if (isinstance(name, type) or value is not None) and (
            payload is not None or delivery is not None
        ):
            raise AuthoringError("Event settings belong to one declaration")
        if isinstance(name, type):
            if value is not None:
                raise AuthoringError("A class registers by its own name")
            words = declarative.declared(name, _EVENT_WORDS, "event")
            built: Event[Any] = Event(payload=words.get("payload"))
            if "delivery" in words:
                built.delivery(words["delivery"])
            declarative.apply_metadata(built, words)
            return self.event(name.__name__, built)
        if value is None:
            value = Event(payload=payload)
            if delivery is not None:
                value.delivery(delivery)
        if value.ref is not None:
            raise AuthoringError("Event is already registered")
        value.ref = self._register("events", name, value.raw)
        self.raw.record(value.raw)
        return value

    @overload
    def failure(
        self,
        name: str,
        code: str | None = None,
        *,
        payload: PropertyInfo | type[Schema] | None = None,
        description: str | None = None,
    ) -> Failure: ...

    @overload
    def failure(self, name: type[declarative.Failure], /) -> Failure: ...

    def failure(
        self,
        name: str | type[declarative.Failure],
        code: str | None = None,
        *,
        payload: PropertyInfo | type[Schema] | None = None,
        description: str | None = None,
    ) -> Failure:
        """Register a failure by name and code, or as a class: `@docs.failure class NotFound(Failure)`."""
        if isinstance(name, type):
            words = declarative.declared(name, _FAILURE_WORDS, "failure")
            declared_failure = self.failure(
                name.__name__,
                words.get("code", declarative.screaming(name.__name__)),
                payload=words.get("payload"),
                description=declarative.docstring(name),
            )
            declarative.apply_metadata(declared_failure, words)
            return declared_failure
        if code is None:
            code = declarative.screaming(name)
        raw = _failure(code)
        if payload is not None:
            raw.payload(payload.ref if isinstance(payload, PropertyInfo) else schema_ref(payload))
        if description is not None:
            raw.description(description)
        ref = self._register("failures", name, raw)
        self.raw.record(raw)
        return Failure._of(ref)

    @overload
    def policy(self, name: type[declarative.Policy], /) -> Policy[Any]: ...

    @overload
    def policy(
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
    def policy(
        self,
        name: str,
        *,
        requires: type[Context] | None = None,
        rule: Expression[Context] | None = None,
        decides: Operation[P, Q] | None = None,
        custom: bool = False,
        includes: tuple[Policy[Context], ...] = (),
    ) -> Policy[NoContext]: ...

    def policy(
        self,
        name: str | type[declarative.Policy],
        *,
        provides: type[ContextType] | None = None,
        requires: type[Context] | None = None,
        rule: Expression[Context] | None = None,
        decides: Operation[P, Q] | None = None,
        custom: bool = False,
        includes: tuple[Policy[Context], ...] = (),
    ) -> Policy[ContextType] | Policy[NoContext]:
        """Register a policy by name, or as a class: `@docs.policy class Verified(Policy)`."""
        if isinstance(name, type):
            words = declarative.declared(name, _POLICY_WORDS, "policy")
            declared_policy = self.policy(
                name.__name__,
                provides=cast("type[Any]", words.get("provides")),
                requires=words.get("requires"),
                rule=words.get("rule"),
                decides=words.get("decides"),
                custom=bool(words.get("custom", False)),
                includes=tuple(words.get("includes", ())),
            )
            text = declarative.docstring(name)
            if text is not None:
                declared_policy.description(text)
            declarative.apply_metadata(declared_policy, words)
            return declared_policy
        if decides is not None and decides.ref is None:
            raise AuthoringError("A deciding operation must be registered first")
        raw = AuthoredPolicy(
            requires,
            provides,
            rule,
            None if decides is None else decides.ref,
            custom,
            tuple(item.ref for item in includes),
        )
        ref = self._register("policies", name, raw)
        self.raw.record(raw)
        return Policy._of(ref, NoContext) if provides is None else Policy._of(ref, provides)

    def view(self, name: str, value: View) -> View:
        if value.ref is not None:
            raise AuthoringError("View is already registered")
        value.ref = self._register("views", name, value.raw)
        self.raw.record(value.raw)
        return value

    @overload
    def workflow(self, name: type[Workflow]) -> Workflow: ...

    @overload
    def workflow(self, name: str, value: Workflow) -> Workflow: ...

    def workflow(self, name: str | type[Workflow], value: Workflow | None = None) -> Workflow:
        if isinstance(name, type) and issubclass(name, Workflow) and value is None:
            value = name()
            names = {item.identity: key for _, key, item, _ in self.raw.entries()}
            flow = Flow(value, names)
            value.steps(flow)
            flow._finish()
            name = name.__name__
        if not isinstance(name, str) or value is None:
            raise AuthoringError("Register a workflow class or a named Workflow declaration")
        if value.ref is not None:
            raise AuthoringError("Workflow is already registered")
        value.ref = self._register("workflows", name, value.raw)
        self.raw.record(value.raw)
        return value

    def read(self, name: str, value: read) -> ReadHandle:
        ref = self._register("queries", name, value.raw)
        self.raw.record(value.raw)
        return ReadHandle._of(ref, value.parameters, value)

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
            if value._contexts:
                raise AuthoringError(
                    "Contextual values require explicit context and builder arguments"
                )
            ref = self._register("expressions", name, value.raw)
            self.raw.record_expression(ref, None, value._sources)
            self.raw.record(value.raw)
            return Expression._of(ref, NoContext, value._sources)
        if value is not None or contexts is None or build is None:
            raise AuthoringError("Use a literal expression or explicit context and builder")
        value = build(Environment(contexts))
        if any(owner is not contexts for owner in value._contexts):
            raise AuthoringError("Expression uses values from a different context declaration")
        built = value.raw
        ref = self._register("expressions", name, built)
        self.raw.record_expression(ref, contexts, value._sources)
        self.raw.record(built)
        return Expression._of(ref, contexts, value._sources)

    @overload
    def computation(self, name: str, value: Expr[T]) -> Calculation[T]: ...

    @overload
    def computation(
        self, name: str, value: Expr[int] | Expr[float]
    ) -> Calculation[int | float]: ...

    @overload
    def computation(
        self,
        name: str,
        *,
        contexts: type[ContextType],
        output: Property[T],
        build: Callable[[Environment[ContextType]], Expr[T]],
    ) -> Computation[ContextType, T]: ...

    @overload
    def computation(
        self,
        name: str,
        *,
        contexts: type[ContextType],
        output: type[S],
        build: Callable[[Environment[ContextType]], ObjectExpr[S]],
    ) -> ObjectComputation[ContextType, S]: ...

    @overload
    def computation(
        self,
        name: str,
        *,
        contexts: type[ContextType],
        output: ProjectionSchema,
        build: Callable[[Environment[ContextType]], ObjectExpr[Schema]],
    ) -> ObjectComputation[ContextType, Schema]: ...

    def computation(
        self,
        name: str,
        value: Expr[T] | Expr[int] | Expr[float] | None = None,
        *,
        contexts: type[ContextType] | None = None,
        output: Property[T] | type[S] | ProjectionSchema | None = None,
        build: Callable[[Environment[ContextType]], Expr[T] | ObjectExpr[S]] | None = None,
    ) -> (
        Calculation[T]
        | Calculation[int | float]
        | Computation[ContextType, T]
        | ObjectComputation[ContextType, S]
    ):
        if value is not None:
            if contexts is not None or output is not None or build is not None:
                raise AuthoringError("Use a direct calculation or explicit contextual computation")
            if value._contexts:
                raise AuthoringError(
                    "Contextual values require explicit context and builder arguments"
                )
            ref = self._register("expressions", name, value.raw)
            self.raw.record_expression(ref, None, value._sources)
            self.raw.record(value.raw)
            return Calculation._of(ref, value._sources)
        if contexts is None or output is None or build is None:
            raise AuthoringError("Contextual computations require contexts, output and builder")
        built = build(Environment(contexts))
        if any(owner is not contexts for owner in built._contexts):
            raise AuthoringError("Computation uses values from a different context declaration")
        if not isinstance(output, Property):
            if not isinstance(output, ProjectionSchema) and (
                not isinstance(output, type) or not issubclass(output, Schema)
            ):
                raise AuthoringError("Computation output must be a property or schema declaration")
            if not isinstance(built, ObjectExpr) or built.schema is not output:
                raise AuthoringError("Object computation result belongs to a different schema")
            ref = self._register("expressions", name, built.raw)
            self.raw.record_expression(ref, contexts, built._sources, output)
            self.raw.record(built.raw)
            return ObjectComputation._of(ref, contexts, output, built._sources)
        ref = self._register("expressions", name, built.raw)
        self.raw.record_expression(ref, contexts, built._sources, output.ref)
        self.raw.record(built.raw)
        return Computation._of(ref, contexts, output, built._sources)

    def transaction(
        self,
        name: str,
        *,
        store: Store | None = None,
        isolation: Isolation | None = None,
        read_only: bool = False,
        input: type[InputSchema] | ProjectionSchema,
        output: type[OutputSchema] | ProjectionSchema,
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


def _group_name(cls_name: str) -> str:
    """`Docs` becomes `docs` and `BillingEngine` becomes `billing-engine`."""
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", "-", cls_name).lower()


class Group(_Declarations):
    def __init_subclass__(cls, abstract: bool = False, **kwargs: Any) -> None:
        """A group written as a class: `class Docs(Domain): ...` is the group `docs`.

        The class itself is the group: `@Docs.operation class Save(Operation)` registers on it.
        `tags`, `roles` and `notes` class words and the docstring describe the group. A class
        extends the abstract group class it names.
        """
        super().__init_subclass__(**kwargs)
        if "__dryv_group__" in cls.__dict__:
            return
        parent = next((base for base in cls.__mro__[1:] if "__dryv_group__" in base.__dict__), None)
        words = {
            name: cls.__dict__[name] for name in ("tags", "roles", "notes") if name in cls.__dict__
        }
        text = declarative.docstring(cls)
        value = Group(
            _group_name(cls.__name__),
            extends=None if parent is None else parent.__dict__["__dryv_group__"],
            abstract=abstract,
        )
        if text is not None:
            value.description(text)
        for word in ("tags", "roles"):
            if word in words:
                getattr(value, word)(*(str(item) for item in words[word]))
        for item in words.get("notes", ()):
            value.notes(item.kind, item.text)
        cls.__dryv_group__ = value  # type: ignore[attr-defined]
        # The class answers for its group: every public method is the group's bound one.
        for name in dir(value):
            if not name.startswith("_") or name == "raw":
                setattr(cls, name, getattr(value, name))

    def __init__(self, name: str, *, extends: Group | None = None, abstract: bool = False) -> None:
        """A group; `abstract=True` makes it a base that owns nothing, `extends=` names its base."""
        super().__init__(SourceGroup(name))
        if extends is not None and not extends.raw._abstract:
            raise AuthoringError(
                f"group {extends.raw.group_name()} is not abstract; only an abstract group is a parent"
            )
        self.raw.base(None if extends is None else extends.raw, abstract=abstract)

    def feature(
        self,
        name: str,
        *,
        scope: str | None = None,
        extends: Feature | None = None,
        abstract: bool = False,
    ) -> Feature:
        """A feature of this group; the same `extends=` and `abstract=` words as a group."""
        raw = self.raw.feature(name, scope=scope)
        if extends is not None and not extends.declaration._abstract:
            raise AuthoringError(f"feature {name} extends a feature that is not abstract")
        raw.base(None if extends is None else extends.declaration, abstract=abstract)
        self.raw.record(raw)
        return Feature(self.raw, raw)

    def application(self, name: str) -> App:
        from dryv.author.modules.composition.app import App, _App

        value = App(name)
        if not isinstance(value, _App):
            raise AuthoringError("Applications require typed app declarations")
        self.raw.register("applications", name, value)
        return value

    def _scope_http(self, value: HttpScope) -> None:
        current = getattr(self.raw, "scope_facets", None)
        storage = None if current is None else current.storage
        self._set_scope(GroupFacets(http=value, storage=storage))

    def _scope_storage(self, value: StorageScope) -> None:
        current = getattr(self.raw, "scope_facets", None)
        http = None if current is None else current.http
        self._set_scope(GroupFacets(http=http, storage=value))

    def _set_scope(self, facets: GroupFacets) -> Group:
        self.raw.facets(http_root=None if facets.http is None else facets.http.root)
        self.raw.scope_facets = facets
        return self

    def parent(self, group: Group) -> Group:
        self.raw.parent(group.raw)
        return self

    def surface(self, name: str, value: Surface) -> Surface:
        if value.ref is not None:
            raise AuthoringError("Surface is already registered")
        value.ref = self.raw.surfaces({name: value.raw})[name]
        self.raw.record(value.raw)
        return value

    def theme(self, name: str, value: Theme) -> Theme:
        if value.ref is not None:
            raise AuthoringError("Theme is already registered")
        value.ref = self.raw.themes({name: value.raw})[name]
        self.raw.record(value.raw)
        return value


class Feature(_Declarations):
    def __init__(self, group: SourceGroup, raw: FeatureDeclaration) -> None:
        super().__init__(group, raw)
        self.declaration = raw

    def _scope_http(self, value: HttpScope) -> None:
        self.declaration.http_scope = value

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


group = Group
