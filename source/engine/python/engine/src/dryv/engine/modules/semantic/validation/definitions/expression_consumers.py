from __future__ import annotations

from dryv.engine.modules.semantic.invariant_forms import null_condition
from dryv.engine.contracts.semantic.definitions.schemas import SchemaUnique
from dryv.engine.contracts.semantic import (
    DryvIR,
    NumberProperty,
    ReferenceTypeExpression,
    TypeExpression,
)
from dryv.engine.modules.semantic.invariant_forms import spatial_calculation
from dryv.engine.modules.semantic.schemas import (
    effective_field,
    effective_fields,
    rule_context_paths,
    rule_spatial_fields,
)
from dryv.engine.modules.semantic.validation.common import _child, _error
from dryv.engine.modules.semantic.validation.common.expressions import (
    _context_path_type,
    validate_expression_result,
)
from dryv.engine.modules.semantic.validation.runtime import RuntimeIRDiagnostic


def _validate_expression_consumers(ir: DryvIR) -> list[RuntimeIRDiagnostic]:
    diagnostics: list[RuntimeIRDiagnostic] = []
    for name, composite in ir.properties.composites.items():
        context_type = TypeExpression(
            root=ReferenceTypeExpression(ref=f"#/properties/composites/{name}")
        )
        for index, invariant in enumerate(composite.invariants):
            diagnostics.extend(
                validate_expression_result(
                    ir,
                    invariant,
                    contexts={"value": context_type},
                    expected="boolean",
                    path=_child("#/properties/composites", name, "invariants", str(index)),
                    code="ir.composite.invariant_type_mismatch",
                    message="composite invariant expression must resolve to boolean",
                )
            )
    for name, schema in ir.schemas.items():
        schema_type = TypeExpression(root=ReferenceTypeExpression(ref=f"#/schemas/{name}"))
        storage = None if schema.facets is None else schema.facets.storage
        fields = dict(effective_fields(ir, name))
        for field_name, field in schema.fields.items():
            if field.generated is None:
                continue
            path = _child("#/schemas", name, "fields", field_name, "generated")
            calculation = spatial_calculation(ir, field.generated.expression)
            source = None if calculation is None else fields.get(calculation.field)
            prop = (
                None
                if field.ref is None
                else ir.properties.primitives.get(
                    field.ref.removeprefix("#/properties/primitives/")
                )
            )
            if (
                calculation is None
                or source is None
                or source.geometry is None
                or source.array is not None
                or source.generated is not None
            ):
                diagnostics.append(
                    _error(
                        "ir.schema.generated_expression",
                        "generated columns require a spatial function of a base geometry field",
                        path,
                    )
                )
            elif (source.nullable or source.optional) and not (field.nullable or field.optional):
                diagnostics.append(
                    _error(
                        "ir.schema.generated_nullability",
                        "a spatial calculation of a nullable geometry requires a nullable result",
                        path,
                    )
                )
            elif calculation.function == "area":
                if not isinstance(prop, NumberProperty) or prop.kind != "double":
                    diagnostics.append(
                        _error(
                            "ir.schema.generated_type", "area requires a double result column", path
                        )
                    )
            elif (
                field.geometry is None
                or field.geometry.srid != source.geometry.srid
                or field.geometry.dimensions is not None
                or (
                    calculation.function == "centroid"
                    and field.geometry.shape not in {"point", "any"}
                )
                or (calculation.function == "envelope" and field.geometry.shape != "any")
            ):
                diagnostics.append(
                    _error(
                        "ir.schema.generated_type",
                        "spatial result requires the source SRID and a compatible geometry shape",
                        path,
                    )
                )
        if schema.soft_delete is not None:
            diagnostics.extend(_validate_marker(ir, name, schema.soft_delete))
        for index, rule in enumerate(schema.unique or []):
            diagnostics.extend(_validate_unique(ir, name, rule, str(index)))
        for index, storage_index in enumerate(
            [] if storage is None or storage.indexes is None else storage.indexes
        ):
            if storage_index.where is None:
                continue
            path = _child("#/schemas", name, "facets", "storage", "indexes", str(index), "where")
            accesses = rule_context_paths(ir, storage_index.where)
            problems = False
            for access in accesses:
                if access.context != "value":
                    problems = True
                    diagnostics.append(
                        _error(
                            "ir.schema.storage_index_unknown_context",
                            f"storage index predicates may only read the 'value' context, not {access.context!r}",
                            path,
                        )
                    )
                elif _context_path_type(ir, schema_type, access.path) is None:
                    problems = True
                    diagnostics.append(
                        _error(
                            "ir.schema.storage_index_unresolved_field",
                            f"storage index predicate reads value.{'.'.join(access.path)}, which is not a field of schema {name!r}",
                            path,
                        )
                    )
            if not problems:
                diagnostics.extend(
                    validate_expression_result(
                        ir,
                        storage_index.where,
                        contexts={"value": schema_type},
                        expected="boolean",
                        path=path,
                        code="ir.schema.storage_index_type_mismatch",
                        message="storage index predicate must resolve to boolean",
                    )
                )
        for index, constraint in enumerate(
            [] if storage is None or storage.constraints is None else storage.constraints
        ):
            if constraint.where is None:
                continue
            path = _child(
                "#/schemas", name, "facets", "storage", "constraints", str(index), "where"
            )
            problems = False
            for access in rule_context_paths(ir, constraint.where):
                if access.context != "value":
                    problems = True
                    diagnostics.append(
                        _error(
                            "ir.schema.storage_constraint_unknown_context",
                            f"storage constraint predicates may only read the 'value' context, not {access.context!r}",
                            path,
                        )
                    )
                elif _context_path_type(ir, schema_type, access.path) is None:
                    problems = True
                    diagnostics.append(
                        _error(
                            "ir.schema.storage_constraint_unresolved_field",
                            f"storage constraint predicate reads value.{'.'.join(access.path)}, which is not a field of schema {name!r}",
                            path,
                        )
                    )
            if not problems:
                diagnostics.extend(
                    validate_expression_result(
                        ir,
                        constraint.where,
                        contexts={"value": schema_type},
                        expected="boolean",
                        path=path,
                        code="ir.schema.storage_constraint_type_mismatch",
                        message="storage constraint predicate must resolve to boolean",
                    )
                )
        for index, rule_decl in enumerate(schema.invariants or []):
            path = _child("#/schemas", name, "invariants", str(index), "rule")
            accesses = rule_context_paths(ir, rule_decl.rule)
            for spatial in rule_spatial_fields(ir, rule_decl.rule):
                target = effective_field(ir, name, spatial)
                if target is None or target.geometry is None:
                    diagnostics.append(
                        _error(
                            "ir.schema.invariant_unresolved_field",
                            f"schema invariant reads {spatial!r} as a geometry, which is not a geometry field of schema {name!r}",
                            path,
                        )
                    )
            problems = False
            for access in accesses:
                if access.context != "value":
                    problems = True
                    diagnostics.append(
                        _error(
                            "ir.schema.invariant_unknown_context",
                            f"schema invariants may only read the 'value' context, "
                            f"not {access.context!r}",
                            path,
                        )
                    )
                elif _context_path_type(ir, schema_type, access.path) is None:
                    problems = True
                    diagnostics.append(
                        _error(
                            "ir.schema.invariant_unresolved_field",
                            f"invariant {rule_decl.name!r} reads value.{'.'.join(access.path)}, "
                            f"which is not a field of schema {name!r}",
                            path,
                        )
                    )
            if problems:
                continue
            diagnostics.extend(
                validate_expression_result(
                    ir,
                    rule_decl.rule,
                    contexts={"value": schema_type},
                    expected="boolean",
                    path=path,
                    code="ir.schema.invariant_type_mismatch",
                    message=f"invariant {rule_decl.name!r} must resolve to boolean",
                )
            )
    return diagnostics


def _validate_unique(
    ir: DryvIR, name: str, rule: SchemaUnique, index: str
) -> list[RuntimeIRDiagnostic]:
    path = _child("#/schemas", name, "unique", index)
    fields = {field for field, _ in effective_fields(ir, name)}
    problems: list[str] = []
    if missing := sorted(set(rule.fields) - fields):
        problems.append(f"unique fields do not resolve: {', '.join(missing)}")
    if rule.failure.ref.removeprefix("#/failures/") not in ir.failures:
        problems.append("a unique rule names a declared failure")
    if rule.when is not None:
        condition = null_condition(ir, rule.when)
        if condition is None or condition[0] not in fields:
            problems.append(
                "a unique condition is one test that a stored field is or is not empty; "
                "keep a time-dependent state in a field and check it in the write"
            )
    return [_error("ir.schema.unique_invalid", message, path) for message in problems]


def _validate_marker(ir: DryvIR, name: str, marker: str) -> list[RuntimeIRDiagnostic]:
    field = effective_field(ir, name, marker)
    temporal = (
        None
        if field is None
        else ir.properties.temporal.get((field.ref or "").removeprefix("#/properties/temporal/"))
    )
    if field is not None and field.nullable and temporal is not None and temporal.kind == "instant":
        return []
    return [
        _error(
            "ir.schema.soft_delete_invalid",
            "the deletion marker is a nullable instant field of the schema",
            _child("#/schemas", name, "soft_delete"),
        )
    ]
