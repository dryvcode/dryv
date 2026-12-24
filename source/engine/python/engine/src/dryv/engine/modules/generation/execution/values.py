from __future__ import annotations

from dryv.engine.contracts.generation.execution import ValueSchema
from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.contracts.semantic.definitions.schemas import FieldShape
from dryv.engine.contracts.semantic.foundation.common import CanonicalValue
from dryv.engine.modules.semantic.schemas import effective_fields


class ValueSchemas:
    def __init__(self, ir: DryvIR) -> None:
        self.ir = ir
        self.definitions: dict[str, ValueSchema] = {}

    def reference(self, ref: str) -> ValueSchema:
        key = ref.removeprefix("#/").replace("/", ".")
        if key not in self.definitions:
            self.definitions[key] = ValueSchema()
            self.definitions[key] = self.definition(ref)
        return ValueSchema(ref=f"#/$defs/{key}")

    def field(self, field: FieldShape) -> ValueSchema:
        if field.ref is not None:
            shape = self.reference(field.ref)
        elif field.geometry is not None:
            shape = ValueSchema(
                type="object",
                properties={
                    "type": ValueSchema(type="string"),
                    "coordinates": ValueSchema(type="array"),
                    "geometries": ValueSchema(type="array"),
                },
                required=["type"],
            )
        else:
            shape = ValueSchema()
        if field.array is not None:
            shape = ValueSchema(
                type="array", items=shape, min_items=field.array.min, max_items=field.array.max
            )
        if field.nullable:
            shape = ValueSchema(any_of=[shape, ValueSchema(type="null")])
        return shape

    def definition(self, ref: str) -> ValueSchema:
        if ref.startswith("#/schemas/"):
            fields = effective_fields(self.ir, ref.removeprefix("#/schemas/"))
            return ValueSchema(
                type="object",
                properties={name: self.field(field) for name, field in fields},
                required=[name for name, field in fields if not field.optional],
                additional_properties=False,
            )
        registry, name = ref.removeprefix("#/properties/").split("/", 1)
        if registry == "primitives":
            prop = self.ir.properties.primitives[name]
            schema = ValueSchema(
                type=prop.type if prop.type != "number" or prop.kind != "integer" else "integer"
            )
            if prop.type == "string" and prop.length is not None:
                schema = schema.model_copy(
                    update={
                        "min_length": prop.length.exact
                        if prop.length.exact is not None
                        else prop.length.min,
                        "max_length": prop.length.exact
                        if prop.length.exact is not None
                        else prop.length.max,
                    }
                )
            if prop.type == "number" and prop.range is not None:
                schema = schema.model_copy(
                    update={
                        "minimum": None if prop.range.min is None else float(prop.range.min),
                        "maximum": None if prop.range.max is None else float(prop.range.max),
                    }
                )
            return schema
        if registry == "enums":
            return ValueSchema(
                enum=[
                    CanonicalValue(root=item.value)
                    for item in self.ir.properties.enums[name].values.values()
                ]
            )
        if registry == "temporal":
            return ValueSchema(type="string")
        if registry == "composites":
            composite_fields = self.ir.properties.composites[name].fields
            return ValueSchema(
                type="object",
                properties={key: self.field(value) for key, value in composite_fields.items()},
                required=[key for key, value in composite_fields.items() if not value.optional],
                additional_properties=False,
            )
        if registry == "records":
            return ValueSchema(
                type="object",
                additional_properties=self.expression(self.ir.properties.records[name].values),
            )
        if registry == "literals":
            return ValueSchema(enum=[CanonicalValue(root=self.ir.properties.literals[name].value)])
        if registry == "unions":
            union = self.ir.properties.unions[name]
            variants: list[ValueSchema] = []
            for tag, member in union.members.items():
                if union.representation == "internal":
                    node = member.root
                    if node.kind != "reference" or not node.ref.startswith("#/schemas/"):
                        raise ValueError(f"internal union {name} requires an object for {tag}")
                    payload = self.definition(node.ref)
                    properties = payload.properties or {}
                    required = payload.required or []
                else:
                    properties = {"value": self.expression(member)}
                    required = ["value"]
                variants.append(
                    ValueSchema(
                        type="object",
                        properties={
                            union.discriminant: ValueSchema(
                                type="string", enum=[CanonicalValue(root=tag)]
                            ),
                            **properties,
                        },
                        required=[union.discriminant, *required],
                        additional_properties=False,
                    )
                )
            return ValueSchema(any_of=variants)
        if registry == "tuples":
            items = self.ir.properties.tuples[name].items
            return ValueSchema(
                type="array",
                prefix_items=[self.expression(item) for item in items],
                items=False,
                min_items=len(items),
                max_items=len(items),
            )
        if registry == "generics":
            generic = self.ir.properties.generics[name]
            from dryv.engine.contracts.semantic.definitions.properties import (
                GenericApplicationProperty,
            )
            from dryv.engine.contracts.semantic.definitions.types import (
                GenericApplicationExpression,
                TypeExpression,
            )

            if isinstance(generic, GenericApplicationProperty):
                return self.expression(
                    TypeExpression(
                        root=GenericApplicationExpression(
                            target=generic.target, arguments=generic.arguments
                        )
                    )
                )
            raise ValueError("generic payloads require a concrete canonical application")
        raise ValueError(f"durable payload schema requires an explicit mapping for {ref}")

    def expression(self, expression: object) -> ValueSchema:
        from dryv.engine.contracts.semantic.definitions.types import TypeExpression

        if not isinstance(expression, TypeExpression):
            raise ValueError("expected typed value expression")
        node = expression.root
        if node.kind == "reference":
            return self.reference(node.ref)
        if node.kind == "primitive":
            return ValueSchema(type=node.name)
        if node.kind == "array":
            return ValueSchema(type="array", items=self.expression(node.items))
        if node.kind == "nullable":
            return ValueSchema(any_of=[self.expression(node.value), ValueSchema(type="null")])
        if node.kind == "record":
            return ValueSchema(type="object", additional_properties=self.expression(node.values))
        if node.kind == "object":
            return ValueSchema(
                type="object",
                properties={key: self.expression(field) for key, field in node.fields.items()},
                required=node.required,
                additional_properties=False,
            )
        if node.kind == "tuple":
            return ValueSchema(
                type="array",
                prefix_items=[self.expression(item) for item in node.items],
                items=False,
                min_items=len(node.items),
                max_items=len(node.items),
            )
        if node.kind == "union":
            return ValueSchema(any_of=[self.expression(item) for item in node.members])
        if node.kind == "literal":
            return ValueSchema(enum=[CanonicalValue(root=node.value)])
        if node.kind == "generic":
            from dryv.engine.contracts.semantic.definitions.properties import (
                GenericDefinitionProperty,
            )
            from dryv.engine.modules.semantic.validation.common.values import _substitute_type

            generic = self.ir.properties.generics[
                node.target.removeprefix("#/properties/generics/")
            ]
            if not isinstance(generic, GenericDefinitionProperty) or len(generic.parameters) != len(
                node.arguments
            ):
                raise ValueError("generic payload application requires a matching definition")
            return self.expression(
                _substitute_type(
                    generic.value,
                    {
                        parameter.name: argument
                        for parameter, argument in zip(
                            generic.parameters, node.arguments, strict=True
                        )
                    },
                )
            )
        raise ValueError(f"durable payload schema does not support inline {node.kind}")

    def close(self, schema: ValueSchema) -> ValueSchema:
        return schema.model_copy(update={"definitions": dict(sorted(self.definitions.items()))})
