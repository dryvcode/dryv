from __future__ import annotations

from typing import Literal, Self

from pydantic import Field, field_validator, model_validator

from .behavior.operations import Event, Failure, Operation, Policy
from .behavior.workflows import Workflow
from .composition.application import Application, Feature, Surface
from .composition.stores import Store
from .composition.theme import Theme
from .definitions.expressions import Expression
from .definitions.properties import Properties
from .definitions.queries import Query, QueryRelatedSelection, QueryResultSource, QuerySelection
from .definitions.schemas import Schema
from .definitions.transactions import TransactionQuery
from .foundation.common import ContractModel, Info
from .foundation.groups import Group
from .interfaces.experience import View


class DryvIR(ContractModel):
    """Canonical Dryv Runtime IR document."""

    version: Literal["dryv.ir/v1alpha1"]
    key: str = Field(min_length=1)
    info: Info
    stores: dict[str, Store] = Field(default_factory=dict)
    groups: dict[str, Group] = Field(default_factory=dict)
    properties: Properties = Field(default_factory=Properties)
    schemas: dict[str, Schema] = Field(default_factory=dict)
    queries: dict[str, Query | TransactionQuery] = Field(default_factory=dict)
    expressions: dict[str, Expression] = Field(default_factory=dict)
    policies: dict[str, Policy] = Field(default_factory=dict)
    failures: dict[str, Failure] = Field(default_factory=dict)
    events: dict[str, Event] = Field(default_factory=dict)
    operations: dict[str, Operation] = Field(default_factory=dict)
    views: dict[str, View] = Field(default_factory=dict)
    workflows: dict[str, Workflow] = Field(default_factory=dict)
    surfaces: dict[str, Surface] = Field(default_factory=dict)
    themes: dict[str, Theme] = Field(default_factory=dict)
    features: dict[str, Feature] = Field(default_factory=dict)
    applications: dict[str, Application] = Field(default_factory=dict)

    @field_validator("stores")
    @classmethod
    def validate_store_names(cls, values: dict[str, Store]) -> dict[str, Store]:
        import re

        if any(re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]*", name) is None for name in values):
            raise ValueError(
                "store names must start with a letter and contain letters, digits, _ or -"
            )
        return values

    @model_validator(mode="after")
    def derive_nested_query_schemas(self) -> Self:
        """Materialize named result nodes, never source code or physical output paths.

        A registered result owns deterministic child names. Explicit existing child declarations
        remain valid and ambiguity is diagnosed by semantic validation.
        """

        def visit(name: str, parent: Schema, selection: dict[str, QuerySelection]) -> None:
            source = parent.from_query
            assert source is not None
            for alias, item in sorted(selection.items()):
                if not isinstance(item, QueryRelatedSelection):
                    continue
                path = [*source.selection_path, alias]
                matches = [
                    (key, value)
                    for key, value in self.schemas.items()
                    if value.from_query is not None
                    and value.from_query.query == source.query
                    and value.from_query.selection_path == path
                ]
                if len(matches) > 1:
                    continue
                if matches:
                    child_name, child = matches[0]
                else:
                    child_name = name + alias[:1].upper() + alias[1:]
                    if child_name in self.schemas:
                        raise ValueError(f"query result child name collision: {child_name}")
                    child = Schema(
                        group=parent.group,
                        feature=parent.feature,
                        role=parent.role,
                        from_query=QueryResultSource(query=source.query, selection_path=path),
                    )
                    self.schemas[child_name] = child
                visit(child_name, child, item.select)

        for name, schema in sorted(tuple(self.schemas.items())):
            source = schema.from_query
            if source is None or source.selection_path:
                continue
            query = self.queries.get(source.query.ref.removeprefix("#/queries/"))
            if isinstance(query, Query):
                visit(name, schema, query.select)
        return self
