"""Boundary encoder: typed author states to canonical Runtime IR JSON.

Author states mirror canonical shapes, so encoding is structural. The encoder resolves typed
references into JSON Pointers, expands ``query.filter='*'``, and resolves projection
selections into canonical projection fields. Runtime then validates the typed result.
"""

from __future__ import annotations

from dataclasses import fields, is_dataclass, replace
from decimal import Decimal
from typing import TYPE_CHECKING, Literal

from dryv.author.contracts import (
    ApplicationExecutionState,
    AssignmentState,
    DeclRef,
    ExecutionValueState,
    FieldArrayState,
    LiteralExpressionState,
    LiteralPropertyState,
    LiteralTypeState,
    OperationPortRefState,
    OperationState,
    ProjectionSelectionState,
    ProjectionUsageState,
    SchemaFieldRefState,
    SchemaFieldState,
    SchemaState,
    TemporalDurationState,
    TransactionValueState,
    ViewContextRefState,
    ViewState,
    WorkflowPortRefState,
    WorkflowStepRefState,
)

from dryv.compiler.modules.resolution.index import AuthoringValidationError, RegistryIndex

if TYPE_CHECKING:
    from _typeshed import DataclassInstance

from dryv.compiler.contracts.json import JsonValue as JsonValue


class Encoder:
    def __init__(self, index: RegistryIndex) -> None:
        self._index = index

    def encode(self, value: object) -> JsonValue:
        index = self._index
        if isinstance(value, DeclRef):
            return {"$ref": index.pointer(value)}
        if isinstance(value, ApplicationExecutionState):
            workflows: list[JsonValue] = [
                {"$ref": pointer}
                for pointer in sorted(index.pointer(item) for item in value.workflows)
            ]
            return {"store": self.encode(value.store), "workflows": workflows}
        if (
            isinstance(value, (ExecutionValueState, TransactionValueState))
            and value.kind == "literal"
        ):
            return {"kind": "literal", "value": self.encode(value.value)}
        if isinstance(value, LiteralPropertyState | LiteralTypeState):
            # Explicit null is a value. Generic optional fields omit None.
            return {**self._object(value), "value": self.encode(value.value)}
        if isinstance(value, TemporalDurationState) and isinstance(value.seconds, float):
            total = Decimal(str(value.seconds)) * 1000
            if total != total.to_integral_value():
                raise AuthoringValidationError("Temporal offsets require whole milliseconds")
            seconds, remainder = divmod(int(total), 1000)
            return self._object(
                replace(value, seconds=seconds, milliseconds=(value.milliseconds or 0) + remainder)
            )
        if isinstance(value, LiteralExpressionState):
            return {"value": self.encode(value.value)}
        if isinstance(value, AssignmentState):
            if value.kind == "literal":
                return {"kind": "literal", "value": self.encode(value.value)}
            return self._object(value)
        if isinstance(value, SchemaFieldRefState):
            return {"$ref": index.pointer(value.schema), "field": value.field}
        if isinstance(value, OperationPortRefState):
            operation = index.operation(value.operation)
            if value.direction == "input":
                if value.index < 0 or value.index >= len(operation.inputs):
                    raise AuthoringValidationError("operation input reference is out of range")
                if value.field is not None and operation.inputs[value.index].name is not None:
                    raise AuthoringValidationError("schema field paths require a schema input")
                reference: dict[str, JsonValue] = {
                    "$ref": index.pointer(value.operation),
                    "direction": "input",
                }
                name = operation.inputs[value.index].name
                if name is None:
                    if len(operation.inputs) != 1 or operation.inputs[0].value.kind != "schema":
                        raise AuthoringValidationError("operation input references require a name")
                    name = value.field
                if name is not None:
                    reference["field"] = name
                if value.path:
                    reference["path"] = list(value.path)
                return reference
            if value.field is not None:
                raise AuthoringValidationError(
                    "explicit field paths currently require an input port"
                )
            if value.index != 0 or not operation.outputs:
                raise AuthoringValidationError("canonical operations have one output")
            result: dict[str, JsonValue] = {
                "$ref": index.pointer(value.operation),
                "direction": "output",
            }
            if value.path:
                result["path"] = list(value.path)
            return result
        if isinstance(value, WorkflowPortRefState):
            return {
                "$ref": index.pointer(value.workflow),
                "direction": value.direction,
                "index": value.index,
            }
        if isinstance(value, WorkflowStepRefState):
            return {"$ref": index.pointer(value.workflow), "step": value.step}
        if isinstance(value, ViewContextRefState):
            return {"$ref": index.pointer(value.view), "context": value.context}
        if isinstance(value, SchemaState):
            return self._schema(value)
        if isinstance(value, OperationState):
            return self._operation(value)
        if isinstance(value, ViewState):
            view = self._object(value)
            if len(value.parts) > 1:
                view["part_order"] = list(value.parts)
            return view
        if isinstance(value, SchemaFieldState):
            encoded = self._object(value, find=self._find(value))
            if value.default_present:
                encoded["default"] = self.encode(value.default)
            return encoded
        if is_dataclass(value) and not isinstance(value, type):
            return self._object(value)
        if isinstance(value, (list, tuple)):
            return [self.encode(item) for item in value]
        if isinstance(value, dict):
            return {str(key): self.encode(item) for key, item in value.items()}
        if value is None or isinstance(value, (bool, int, float, str)):
            return value
        raise AuthoringValidationError(f"cannot encode author value of type {type(value).__name__}")

    def _object(self, value: DataclassInstance, **overrides: JsonValue) -> dict[str, JsonValue]:
        result: dict[str, JsonValue] = {}
        for item in fields(value):
            if item.metadata.get("internal"):
                continue
            raw = getattr(value, item.name)
            if raw is None:
                continue
            key = item.metadata.get("key", item.name)
            if key == "$ref" and isinstance(raw, DeclRef):
                result[key] = self._index.pointer(raw)
            else:
                result[key] = self.encode(raw)
        for key, override in overrides.items():
            if override is None:
                result.pop(key, None)
            else:
                result[key] = override
        return result

    def _find(self, value: SchemaFieldState) -> JsonValue:
        query = value.find
        if query is None:
            return None
        capabilities = self._index.query_capabilities(value)
        requested = capabilities.operators if query.filter == "*" else query.filter
        for operator in requested or ():
            if operator not in capabilities.operators:
                raise AuthoringValidationError(
                    f"query operator {operator} is not supported by this field target and usage"
                )
        if query.sort and not capabilities.sortable:
            raise AuthoringValidationError("query sort is not supported by this field target")
        if query.search and not capabilities.searchable:
            raise AuthoringValidationError("query search is only supported by string properties")
        if query.allow_nested and not capabilities.nested:
            raise AuthoringValidationError(
                "query allow_nested requires a schema or composite target"
            )
        result: dict[str, JsonValue] = {}
        if requested is not None:
            filters: list[JsonValue] = [str(operator) for operator in sorted(requested)]
            result["filter"] = filters
        if query.sort:
            result["sort"] = True
        if query.search:
            result["search"] = True
        if query.allow_nested:
            result["allow_nested"] = True
        if query.select is not None:
            result["select"] = query.select
        return result

    def _schema(self, value: SchemaState) -> dict[str, JsonValue]:
        projection = None if value.projection is None else self._projection(value, value.projection)
        result = self._object(value, projection=projection)
        order: list[JsonValue] = list(value.fields)
        if isinstance(projection, dict):
            projected = projection["fields"]
            assert isinstance(projected, dict)
            order = [*projected, *order]
        if order:
            result["field_order"] = order
        return result

    def _operation(self, value: OperationState) -> dict[str, JsonValue]:
        if len(value.outputs) > 1:
            raise AuthoringValidationError("canonical operations support one output")
        inputs: JsonValue = None
        if (
            len(value.inputs) == 1
            and value.inputs[0].name is None
            and value.inputs[0].value.kind == "schema"
        ):
            inputs = {"schema": self.encode(value.inputs[0].value)}
        elif value.inputs:
            input_fields: list[JsonValue] = []
            for port in value.inputs:
                if port.name is None:
                    raise AuthoringValidationError("operation inputs require names")
                entry: dict[str, JsonValue] = {
                    "name": port.name,
                    "value": self.encode(port.value),
                }
                if port.optional:
                    entry["optional"] = True
                if port.sensitive:
                    entry["sensitive"] = True
                if port.stream:
                    entry["stream"] = True
                if port.array is not None:
                    entry["array"] = self.encode(port.array)
                input_fields.append(entry)
            inputs = {"fields": input_fields}
        output: JsonValue = None
        if value.outputs:
            output = {"value": self.encode(value.outputs[0].value)}
            if value.output_array:
                output["array"] = {}
            if value.output_stream:
                output["stream"] = True
        result = self._object(value)
        if value.scope is not None:
            bindings = sorted(
                value.scope.bindings,
                key=lambda item: (
                    self._index.pointer(item.target.schema),
                    item.target.field,
                    self._index.pointer(item.source.policy),
                    item.source.name,
                ),
            )
            result["scope"] = {"bindings": [self.encode(item) for item in bindings]}
        result.pop("inputs", None)
        result.pop("outputs", None)
        result.pop("output_array", None)
        result.pop("output_stream", None)
        unknown = result.pop("unknown_properties", None)
        if inputs is not None:
            if unknown is not None and isinstance(inputs, dict):
                inputs = {**inputs, "unknown_properties": unknown}
            result["input"] = inputs
        if output is not None:
            result["output"] = output
        return result

    # -- projections -------------------------------------------------------------------

    def effective_fields(
        self, ref: DeclRef, active: frozenset[int] = frozenset()
    ) -> dict[str, SchemaFieldState]:
        name = self._index.resolve(ref)
        if id(ref.identity) in active:
            raise AuthoringValidationError(f"schema inheritance cycle detected at {name}")
        schema = self._index.schema(ref)
        active = active | {id(ref.identity)}
        result: dict[str, SchemaFieldState] = {}
        if schema.extends is not None:
            result.update(self.effective_fields(schema.extends, active))
        if schema.projection is not None:
            source = self.effective_fields(schema.projection.source)
            for output, (source_name, usage) in self._projection_fields(schema.projection).items():
                base = source[source_name]
                result[output] = replace(
                    base,
                    optional=_amend(None if usage is None else usage.optional, base.optional),
                    nullable=_amend(None if usage is None else usage.nullable, base.nullable),
                    array=_amend_array(None if usage is None else usage.array, base.array),
                )
        for field_name, spec in schema.fields.items():
            if field_name in result:
                raise AuthoringValidationError(
                    f"schema {name} redefines effective field {field_name}"
                )
            result[field_name] = spec
        return result

    def _eligible(self, spec: SchemaFieldState, purpose: str, policies: set[int]) -> bool:
        if purpose == "custom":
            return True
        if spec.sensitive:
            return False
        policy = spec.policy
        required = (
            None
            if policy is None
            else (policy.read if purpose in {"read", "find"} else policy.write)
        )
        if required is not None and id(required.identity) not in policies:
            return False
        if purpose == "read":
            return True
        if purpose == "create":
            return (
                spec.generated is None
                and spec.mutation not in {"system", "context", "transition"}
                and spec.related is None
            )
        if purpose == "edit":
            return spec.mutation is None and spec.related is None
        return spec.find is not None

    def _projection_fields(
        self, selection: ProjectionSelectionState
    ) -> dict[str, tuple[str, ProjectionUsageState | None]]:
        source_name = self._index.resolve(selection.source)
        source = self._index.schema(selection.source)
        if source.projection is not None:
            raise AuthoringValidationError(
                f"projection source {source_name} is itself a projection"
            )
        if source.abstract:
            raise AuthoringValidationError(f"projection source {source_name} cannot be abstract")
        fields_ = self.effective_fields(selection.source)
        policies = {id(policy.identity) for policy in selection.policies or ()}
        # Keys only: a dict keeps the source's declared order where a set would not.
        eligible = dict.fromkeys(
            name
            for name, spec in fields_.items()
            if self._eligible(spec, selection.purpose, policies)
        )
        if selection.purpose == "custom" and selection.pick is None:
            raise AuthoringValidationError(
                "custom projection requires an explicit non-empty pick selection"
            )
        if selection.pick is not None and selection.omit is not None:
            raise AuthoringValidationError("projection cannot combine pick and omit")
        if selection.pick is not None:
            for name in selection.pick:
                if name not in fields_:
                    raise AuthoringValidationError(
                        f"projection selects unknown field {source_name}.{name}"
                    )
                if name not in eligible:
                    raise AuthoringValidationError(
                        f"projection purpose {selection.purpose} cannot select {source_name}.{name}"
                    )
            selected = dict.fromkeys(selection.pick)
        else:
            selected = dict(eligible)
            for name in selection.omit or ():
                if name not in eligible:
                    raise AuthoringValidationError(f"projection cannot omit {source_name}.{name}")
                selected.pop(name, None)
        if not selected:
            raise AuthoringValidationError(
                f"projection from {source_name} must resolve at least one field"
            )
        for name in [*selection.rename, *selection.usage, *selection.also]:
            if name not in selected:
                raise AuthoringValidationError(
                    f"projection references unselected field {source_name}.{name}"
                )
        result: dict[str, tuple[str, ProjectionUsageState | None]] = {}
        for name in selected:
            output = selection.rename.get(name, name)
            if output in result:
                raise AuthoringValidationError(f"duplicate projection output field {output}")
            result[output] = (name, selection.usage.get(name))
            for extra in selection.also.get(name, ()):
                if extra in result or extra in selection.rename.values():
                    raise AuthoringValidationError(f"duplicate projection output field {extra}")
                result[extra] = (name, selection.usage.get(name))
        return result

    def _projection(self, owner: SchemaState, selection: ProjectionSelectionState) -> JsonValue:
        if owner.abstract or owner.extends is not None or owner.facets is not None:
            raise AuthoringValidationError(
                "projected schemas cannot be abstract, extend another schema, or define facets"
            )
        resolved = self._projection_fields(selection)
        for name in resolved:
            if name in owner.fields:
                raise AuthoringValidationError(
                    f"projection output field {name} collides with a local field"
                )
        projected: dict[str, JsonValue] = {}
        for output, (source_name, usage) in resolved.items():
            entry: dict[str, JsonValue] = {"from": source_name}
            if usage is not None:
                if usage.optional is not None:
                    entry["optional"] = usage.optional
                if usage.nullable is not None:
                    entry["nullable"] = usage.nullable
                if usage.array is not None:
                    entry["array"] = False if usage.array is False else self.encode(usage.array)
            projected[output] = entry
        result: dict[str, JsonValue] = {
            "source": self.encode(selection.source),
            "purpose": selection.purpose,
            "fields": projected,
        }
        if selection.policies is not None:
            result["policies"] = self.encode(selection.policies)
        return result


def _amend(amended: bool | None, base: Literal[True] | None) -> Literal[True] | None:
    if amended is None:
        return base
    return True if amended else None


def _amend_array(
    amended: Literal[False] | FieldArrayState | None, base: FieldArrayState | None
) -> FieldArrayState | None:
    if amended is None:
        return base
    return None if amended is False else amended
