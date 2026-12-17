from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass

from pydantic import BaseModel

from dryv.engine.contracts.semantic import DryvIR, SchemaField
from dryv.engine.contracts.semantic.definitions.queries import QueryColumn, QueryRelation

from .schemas import effective_field, effective_storage_store


@dataclass(frozen=True, slots=True)
class QueryPath:
    schema: str
    many: bool = False
    nullable: bool = False


def is_query_entity(ir: DryvIR, name: str) -> bool:
    schema = ir.schemas.get(name)
    if schema is None or schema.abstract or schema.facets is None:
        return False
    storage = schema.facets.storage
    return storage is not None and storage.kind == "persistent" and storage.name is not None


def resolve_query_path(ir: DryvIR, root: str, path: list[QueryRelation]) -> QueryPath:
    current = QueryPath(root)
    store = effective_storage_store(ir, root)
    for step in path:
        owner = step.field.ref.removeprefix("#/schemas/")
        if not is_query_entity(ir, owner):
            raise ValueError(f"relation owner {owner!r} must be a stored schema")
        field = effective_field(ir, owner, step.field.field)
        relation = None if field is None else field.relation
        if (
            field is None
            or relation is None
            or (
                relation.enforcement != "foreign-key"
                and (
                    relation.resolver is not None
                    or effective_storage_store(ir, owner) is None
                    or effective_storage_store(ir, owner)
                    != effective_storage_store(ir, relation.target.ref.removeprefix("#/schemas/"))
                )
            )
        ):
            raise ValueError(
                f"{owner}.{step.field.field} must declare a same-store joinable relation"
            )
        if relation.cardinality not in {"many-to-one", "one-to-one"}:
            raise ValueError(f"relation cardinality {relation.cardinality!r} is unsupported")
        target = relation.target.ref.removeprefix("#/schemas/")
        if step.direction == "forward":
            if owner != current.schema:
                raise ValueError(f"cannot follow {owner!r} from {current.schema!r}")
            next_schema = target
            many = current.many
            nullable = (
                current.nullable
                or relation.enforcement == "reference"
                or bool(field.nullable or field.optional)
            )
        else:
            if target != current.schema:
                raise ValueError(f"cannot reverse {owner!r} from {current.schema!r}")
            next_schema = owner
            many = current.many or relation.cardinality == "many-to-one"
            nullable = True
        if not is_query_entity(ir, next_schema):
            raise ValueError(f"relation target {next_schema!r} must be a stored schema")
        if effective_storage_store(ir, next_schema) != store:
            raise ValueError("query relation paths must remain in one logical store")
        current = QueryPath(next_schema, many, nullable)
    return current


def resolve_query_column(
    ir: DryvIR, root: str, column: QueryColumn, *, allow_array: bool = False
) -> tuple[QueryPath, SchemaField]:
    path = resolve_query_path(ir, root, column.path)
    if path.many:
        raise ValueError("a scalar column cannot traverse a to-many path")
    if column.field.ref != f"#/schemas/{path.schema}":
        raise ValueError(f"column must belong to {path.schema!r}")
    field = effective_field(ir, path.schema, column.field.field)
    if (
        field is None
        or field.kind not in {"property", "geometry"}
        or (field.array is not None and not allow_array)
        or field.related
    ):
        raise ValueError(f"{path.schema}.{column.field.field} must be a stored scalar property")
    return path, field


def query_relations(node: object) -> Iterator[QueryRelation]:
    if isinstance(node, QueryRelation):
        yield node
    elif isinstance(node, BaseModel):
        for name in type(node).model_fields:
            yield from query_relations(getattr(node, name))
    elif isinstance(node, list):
        for item in node:
            yield from query_relations(item)
    elif isinstance(node, dict):
        for item in node.values():
            yield from query_relations(item)


def entered_schema(ir: DryvIR, relation: QueryRelation) -> str | None:
    child = relation.field.ref.removeprefix("#/schemas/")
    field = effective_field(ir, child, relation.field.field)
    if field is None or field.relation is None:
        return None
    if relation.direction == "forward":
        return field.relation.target.ref.removeprefix("#/schemas/")
    return child
