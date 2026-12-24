from __future__ import annotations

from dryv.engine.contracts.semantic import (
    CanonicalValue,
    DryvIR,
    GenericApplicationExpression,
    GenericApplicationProperty,
    GenericDefinitionProperty,
    RecordTypeExpression,
    ReferenceTypeExpression,
    TupleTypeExpression,
    TypeExpression,
)
from dryv.engine.modules.semantic.schemas import effective_fields
from dryv.engine.modules.semantic.validation.common import (
    _child,
    _error,
    _matches,
    _primitive_matches,
    _reference_kind,
    _registry_name,
    _validate_field_reference,
    _validate_group_reference,
    _validate_primitive_property,
    _validate_type,
    _validate_type_cycles,
)
from dryv.engine.modules.semantic.validation.common.temporal import (
    _temporal_matches,
    _validate_temporal_property,
)
from dryv.engine.modules.semantic.validation.runtime import RuntimeIRDiagnostic


def _reference_expression(ref: str) -> TypeExpression:
    return TypeExpression(
        root=ReferenceTypeExpression.model_validate({"kind": "reference", "$ref": ref})
    )


def _property_exists(ir: DryvIR, kind: str, name: str) -> bool:
    if kind == "primitive":
        return name in ir.properties.primitives
    if kind == "enum":
        return name in ir.properties.enums
    if kind == "composite":
        return name in ir.properties.composites
    if kind == "literal":
        return name in ir.properties.literals
    if kind == "union":
        return name in ir.properties.unions
    if kind == "record":
        return name in ir.properties.records
    if kind == "tuple":
        return name in ir.properties.tuples
    if kind == "generic":
        return name in ir.properties.generics
    if kind == "temporal":
        return name in ir.properties.temporal
    return False


def _validate_group_hierarchy(ir: DryvIR) -> list[RuntimeIRDiagnostic]:
    diagnostics: list[RuntimeIRDiagnostic] = []
    reported: set[frozenset[str]] = set()
    for name, group in ir.groups.items():
        diagnostics.extend(
            _validate_group_reference(ir, group.parent, _child("#/groups", name, "parent"))
        )
    for start in ir.groups:
        chain: list[str] = []
        current = start
        while current in ir.groups:
            if current in chain:
                cycle = chain[chain.index(current) :]
                marker = frozenset(cycle)
                if marker not in reported:
                    reported.add(marker)
                    diagnostics.append(
                        _error(
                            "ir.group.cycle",
                            "group hierarchy contains a cycle: " + " -> ".join([*cycle, current]),
                            _child("#/groups", current, "parent"),
                        )
                    )
                break
            chain.append(current)
            parent = ir.groups[current].parent
            if parent is None:
                break
            next_name = _registry_name(parent.ref, "groups")
            if next_name is None:
                break
            current = next_name
    return diagnostics


def _validate_definition_value(
    ir: DryvIR,
    *,
    ref: str,
    value: CanonicalValue,
    path: str,
) -> list[RuntimeIRDiagnostic]:
    if _matches(ir, _reference_expression(ref), value):
        return []
    return [
        _error(
            "ir.example.type_mismatch",
            "example does not conform to the reusable property definition",
            path,
        )
    ]


def _validate_examples(
    ir: DryvIR,
    ref: str,
    examples: list[CanonicalValue],
    path: str,
) -> list[RuntimeIRDiagnostic]:
    diagnostics: list[RuntimeIRDiagnostic] = []
    for index, example in enumerate(examples):
        diagnostics.extend(
            _validate_definition_value(
                ir,
                ref=ref,
                value=example,
                path=_child(path, "examples", str(index)),
            )
        )
    return diagnostics


def _validate_property_metadata(
    ir: DryvIR,
    *,
    kind: str,
    registry_name: str,
    name: str,
    definition: object,
) -> list[RuntimeIRDiagnostic]:
    diagnostics: list[RuntimeIRDiagnostic] = []
    path = _child("#/properties", registry_name, name)
    group = getattr(definition, "group", None)
    diagnostics.extend(_validate_group_reference(ir, group, _child(path, "group")))

    deprecated = getattr(definition, "deprecated", None)
    if deprecated is not None and deprecated.replaced_by is not None:
        target = _reference_kind(deprecated.replaced_by.ref)
        if target is None or target[0] == "schema" or not _property_exists(ir, *target):
            diagnostics.append(
                _error(
                    "ir.property.invalid_replacement",
                    f"replacement reference {deprecated.replaced_by.ref!r} does not resolve to a property",
                    _child(path, "deprecated", "replaced_by"),
                )
            )
        elif target == (kind, name):
            diagnostics.append(
                _error(
                    "ir.property.invalid_replacement",
                    "a deprecated property cannot replace itself",
                    _child(path, "deprecated", "replaced_by"),
                )
            )
    return diagnostics


def _validate_properties(ir: DryvIR) -> list[RuntimeIRDiagnostic]:
    diagnostics: list[RuntimeIRDiagnostic] = []

    for name, primitive in ir.properties.primitives.items():
        path = _child("#/properties/primitives", name)
        diagnostics.extend(
            _validate_property_metadata(
                ir,
                kind="primitive",
                registry_name="primitives",
                name=name,
                definition=primitive,
            )
        )
        diagnostics.extend(_validate_primitive_property(name, primitive))
        for index, example in enumerate(primitive.examples):
            if not _primitive_matches(primitive, example):
                diagnostics.append(
                    _error(
                        "ir.example.type_mismatch",
                        "example does not conform to primitive definition",
                        _child(path, "examples", str(index)),
                    )
                )

    for name, temporal in ir.properties.temporal.items():
        path = _child("#/properties/temporal", name)
        diagnostics.extend(
            _validate_property_metadata(
                ir,
                kind="temporal",
                registry_name="temporal",
                name=name,
                definition=temporal,
            )
        )
        diagnostics.extend(_validate_temporal_property(ir, name, temporal))
        for index, example in enumerate(temporal.examples):
            if not _temporal_matches(ir, temporal, example):
                diagnostics.append(
                    _error(
                        "ir.example.type_mismatch",
                        "example does not conform to temporal definition",
                        _child(path, "examples", str(index)),
                    )
                )

    for name, enum in ir.properties.enums.items():
        path = _child("#/properties/enums", name)
        diagnostics.extend(
            _validate_property_metadata(
                ir,
                kind="enum",
                registry_name="enums",
                name=name,
                definition=enum,
            )
        )
        allowed = [member.value for member in enum.values.values()]
        for index, example in enumerate(enum.examples):
            if not any(
                type(example.root) is type(item) and example.root == item for item in allowed
            ):
                diagnostics.append(
                    _error(
                        "ir.example.type_mismatch",
                        "example is not an enum member value",
                        _child(path, "examples", str(index)),
                    )
                )

    for name, composite in ir.properties.composites.items():
        path = _child("#/properties/composites", name)
        diagnostics.extend(
            _validate_property_metadata(
                ir,
                kind="composite",
                registry_name="composites",
                name=name,
                definition=composite,
            )
        )
        for field_name, field in composite.fields.items():
            diagnostics.extend(
                _validate_field_reference(ir, field, _child(path, "fields", field_name))
            )
        diagnostics.extend(
            _validate_examples(
                ir,
                f"#/properties/composites/{name}",
                composite.examples,
                path,
            )
        )

    for name, literal in ir.properties.literals.items():
        path = _child("#/properties/literals", name)
        diagnostics.extend(
            _validate_property_metadata(
                ir,
                kind="literal",
                registry_name="literals",
                name=name,
                definition=literal,
            )
        )
        diagnostics.extend(
            _validate_examples(ir, f"#/properties/literals/{name}", literal.examples, path)
        )

    for name, union in ir.properties.unions.items():
        path = _child("#/properties/unions", name)
        diagnostics.extend(
            _validate_property_metadata(
                ir,
                kind="union",
                registry_name="unions",
                name=name,
                definition=union,
            )
        )
        if union.representation != "internal" and union.discriminant == "value":
            diagnostics.append(
                _error(
                    "ir.union.tag_collision",
                    "adjacent union tag conflicts with value",
                    _child(path, "discriminant"),
                )
            )
        for member_name, member in union.members.items():
            member_path = _child(path, "members", member_name)
            diagnostics.extend(_validate_type(ir, member, member_path))
            if union.representation == "internal":
                node = member.root
                if not isinstance(node, ReferenceTypeExpression) or not node.ref.startswith(
                    "#/schemas/"
                ):
                    diagnostics.append(
                        _error(
                            "ir.union.object_required",
                            "an internal union member must reference an object schema",
                            member_path,
                        )
                    )
                    continue
                schema = node.ref.removeprefix("#/schemas/")
                if schema in ir.schemas and union.discriminant in dict(
                    effective_fields(ir, schema)
                ):
                    diagnostics.append(
                        _error(
                            "ir.union.tag_collision",
                            f"schema {schema} already defines discriminator {union.discriminant}",
                            member_path,
                        )
                    )
        diagnostics.extend(
            _validate_examples(ir, f"#/properties/unions/{name}", union.examples, path)
        )

    for name, record in ir.properties.records.items():
        path = _child("#/properties/records", name)
        diagnostics.extend(
            _validate_property_metadata(
                ir,
                kind="record",
                registry_name="records",
                name=name,
                definition=record,
            )
        )
        expression = TypeExpression(
            root=RecordTypeExpression(keys=record.keys, values=record.values)
        )
        diagnostics.extend(_validate_type(ir, expression, path))
        diagnostics.extend(
            _validate_examples(ir, f"#/properties/records/{name}", record.examples, path)
        )

    for name, tuple_property in ir.properties.tuples.items():
        path = _child("#/properties/tuples", name)
        diagnostics.extend(
            _validate_property_metadata(
                ir,
                kind="tuple",
                registry_name="tuples",
                name=name,
                definition=tuple_property,
            )
        )
        expression = TypeExpression(root=TupleTypeExpression(items=tuple_property.items))
        diagnostics.extend(_validate_type(ir, expression, path))
        diagnostics.extend(
            _validate_examples(
                ir,
                f"#/properties/tuples/{name}",
                tuple_property.examples,
                path,
            )
        )

    for name, generic in ir.properties.generics.items():
        path = _child("#/properties/generics", name)
        diagnostics.extend(
            _validate_property_metadata(
                ir,
                kind="generic",
                registry_name="generics",
                name=name,
                definition=generic,
            )
        )
        if isinstance(generic, GenericDefinitionProperty):
            scope = frozenset(parameter.name for parameter in generic.parameters)
            diagnostics.extend(_validate_type(ir, generic.value, _child(path, "value"), scope))
        elif isinstance(generic, GenericApplicationProperty):
            expression = TypeExpression(
                root=GenericApplicationExpression(
                    target=generic.target,
                    arguments=generic.arguments,
                )
            )
            diagnostics.extend(_validate_type(ir, expression, path))
            diagnostics.extend(
                _validate_examples(
                    ir,
                    f"#/properties/generics/{name}",
                    generic.examples,
                    path,
                )
            )

    diagnostics.extend(_validate_type_cycles(ir))
    return diagnostics
