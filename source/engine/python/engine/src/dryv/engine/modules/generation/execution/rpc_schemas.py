"""Closed JSON Schema documents for the values visible at an RPC boundary."""

from __future__ import annotations

from dryv.engine.contracts.generation.value_schema import ValueSchema
from dryv.engine.contracts.semantic import DryvIR, Operation
from dryv.engine.contracts.semantic.foundation.common import CanonicalValue
from dryv.engine.modules.semantic.operations import operation_input_fields

from .values import ValueSchemas


class RpcSchemas(ValueSchemas):
    def reference(self, ref: str) -> ValueSchema:
        if ref.startswith(
            ("#/properties/primitives/", "#/properties/enums/", "#/properties/temporal/")
        ):
            return self.definition(ref)
        return super().reference(ref)

    def definition(self, ref: str) -> ValueSchema:
        if not ref.startswith("#/properties/unions/"):
            return super().definition(ref)
        union = self.ir.properties.unions[ref.removeprefix("#/properties/unions/")]
        return ValueSchema(
            any_of=[
                ValueSchema(
                    type="object",
                    properties={
                        union.discriminant: ValueSchema(
                            type="string", enum=[CanonicalValue(root=name)]
                        ),
                        "value": self.expression(member),
                    },
                    required=[union.discriminant, "value"],
                    additional_properties=False,
                )
                for name, member in union.members.items()
            ]
        )


def rpc_schema(ir: DryvIR, operation: Operation, *, output: bool) -> str | None:
    schemas = RpcSchemas(ir)
    if output:
        if operation.output is None:
            return None
        port = operation.output
        shape = schemas.definition(port.value.ref)
        if port.array is not None:
            shape = ValueSchema(
                type="array", items=shape, min_items=port.array.min, max_items=port.array.max
            )
    else:
        fields = operation_input_fields(ir, operation)
        properties: dict[str, ValueSchema] = {}
        for field in fields:
            if field.field is not None:
                value = schemas.field(field.field)
            elif field.value is not None:
                value = schemas.reference(field.value.ref)
                if field.array is not None:
                    value = ValueSchema(
                        type="array",
                        items=value,
                        min_items=field.array.min,
                        max_items=field.array.max,
                    )
            else:
                raise ValueError(f"RPC field {field.name!r} has no value schema")
            properties[field.name] = value
        shape = ValueSchema(
            type="object",
            properties=properties,
            required=[field.name for field in fields if not field.optional],
            additional_properties=False,
        )
    return schemas.close(shape).model_dump_json(by_alias=True, exclude_none=True)
