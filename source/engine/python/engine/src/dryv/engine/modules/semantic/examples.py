"""Rule-aware schema examples: check an example against the schema's invariants, or derive one that holds."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Literal

from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.modules.generation.memo import ObjectMemo
from dryv.engine.modules.semantic.example_synthesis import Synthesised, allows, shifted, synthesise
from dryv.engine.modules.semantic.schemas import (
    effective_fields,
    effective_invariants,
    rule_context_paths,
)


def _value(raw: object) -> object:
    """Plain Python for a canonical value, at every depth."""
    raw = getattr(raw, "root", raw)
    if isinstance(raw, dict):
        return {key: _value(item) for key, item in raw.items()}
    if isinstance(raw, list):
        return [_value(item) for item in raw]
    return raw


def invariant_violations(ir: DryvIR, schema_name: str, example: Mapping[str, Any]) -> list[str]:
    """Names of the invariants the example breaks. A rule that cannot be evaluated on it is not counted."""
    # Imported here: the validation package imports this module.
    from dryv.engine.modules.semantic.validation.common.expressions import evaluate_expression

    fields = dict(effective_fields(ir, schema_name))
    # Fields the example leaves out are null for a rule, as they are for a stored row.
    value = {name: _value(example.get(name)) for name in fields}
    broken: list[str] = []
    for invariant in effective_invariants(ir, schema_name):
        try:
            holds = evaluate_expression(ir, invariant.rule, contexts={"value": value})
        except (ValueError, TypeError):
            continue
        if holds is not True:
            broken.append(invariant.name)
    return broken


ExampleOrigin = Literal["authored-schema", "authored-property", "enum-value", "synthesised"]


@dataclass(frozen=True, slots=True)
class ExampleSource:
    """Where one part of a derived example came from. `field` is None for a whole authored example."""

    field: str | None
    origin: ExampleOrigin
    rule: str | None = None


@dataclass(frozen=True, slots=True)
class DerivedExample:
    value: dict[str, Any]
    sources: tuple[ExampleSource, ...]


_synthesised = ObjectMemo[object, Synthesised | None](synthesise)


def _property_example(ir: DryvIR, ref: str | None) -> tuple[object, ExampleSource, object] | None:
    """The authored example, else an enum's first value, else a synthesised witness; None when none is safe."""
    if ref is None:
        return None
    name = ref.rsplit("/", 1)[-1]
    for registry in (ir.properties.primitives, ir.properties.temporal, ir.properties.enums):
        item = registry.get(name)
        if item is None:
            continue
        examples = getattr(item, "examples", None)
        if examples:
            return _value(examples[0]), ExampleSource("", "authored-property"), item
        members = getattr(item, "values", None)
        if members:
            return _value(next(iter(members.values())).value), ExampleSource("", "enum-value"), item
        made = _synthesised(item)
        if made is not None:
            return made.value, ExampleSource("", "synthesised", made.rule), item
    return None


def _ordered(
    sources: dict[str, ExampleSource], example: dict[str, Any]
) -> tuple[ExampleSource, ...]:
    return tuple(sources[name] for name in example if name in sources)


def _repairs(
    example: dict[str, Any],
    names: list[str],
    nullable: set[str],
    shiftable: dict[str, object],
) -> list[dict[str, Any]]:
    """Candidate fixes for a broken rule: swap two of its fields' values, or null one that may be null."""
    candidates: list[dict[str, Any]] = []
    for index, left in enumerate(names):
        for right in names[index + 1 :]:
            swapped = dict(example)
            swapped[left], swapped[right] = example.get(right), example.get(left)
            candidates.append(swapped)
        for step in (1, -1) if left in shiftable else ():
            moved = shifted(example.get(left), step)
            if moved is not None and allows(shiftable[left], moved):
                candidates.append({**example, left: moved})
        if left in nullable:
            cleared = dict(example)
            cleared[left] = None
            candidates.append(cleared)
    return candidates


def derive_example(ir: DryvIR, schema_name: str) -> dict[str, Any] | None:
    """The value of `derive_example_with_sources`."""
    derived = derive_example_with_sources(ir, schema_name)
    return None if derived is None else derived.value


def derive_example_with_sources(ir: DryvIR, schema_name: str) -> DerivedExample | None:
    """A valid example of the schema, or None when one cannot be made safely.

    The first authored example wins when it satisfies the invariants. Otherwise every required field takes its
    property's first example (or an enum's first value); a broken invariant is repaired by swapping the values
    of two fields it reads (an ordered pair) or by nulling a nullable one (at most one of several keys). The
    result is accepted only when every invariant then holds.
    """
    schema = ir.schemas.get(schema_name)
    if schema is None:
        return None
    for authored in schema.examples or []:
        candidate = _value(authored)
        if isinstance(candidate, dict) and not invariant_violations(ir, schema_name, candidate):
            return DerivedExample(candidate, (ExampleSource(None, "authored-schema"),))
    fields = dict(effective_fields(ir, schema_name))
    example: dict[str, Any] = {}
    sources: dict[str, ExampleSource] = {}
    shiftable: dict[str, object] = {}
    for name, field in fields.items():
        if field.optional or field.nullable or field.generated is not None:
            continue
        if field.kind != "property" or field.array is not None:
            return None
        found = _property_example(ir, field.ref)
        if found is None:
            return None
        example[name] = found[0]
        sources[name] = ExampleSource(name, found[1].origin, found[1].rule)
        if found[1].origin == "synthesised":
            shiftable[name] = found[2]
    nullable = {name for name, field in fields.items() if field.nullable or field.optional}
    for _ in range(len(effective_invariants(ir, schema_name)) + 1):
        broken = invariant_violations(ir, schema_name, example)
        if not broken:
            return DerivedExample(example, _ordered(sources, example))
        fixed = False
        for invariant in effective_invariants(ir, schema_name):
            if invariant.name != broken[0]:
                continue
            names = sorted(
                {
                    access.path[0]
                    for access in rule_context_paths(ir, invariant.rule)
                    if access.context == "value" and access.path
                }
            )
            for candidate in _repairs(example, names, nullable, shiftable):
                if len(invariant_violations(ir, schema_name, candidate)) < len(broken):
                    example, fixed = {k: v for k, v in candidate.items() if v is not None}, True
                    break
        if not fixed:
            return None
    if invariant_violations(ir, schema_name, example):
        return None
    return DerivedExample(example, _ordered(sources, example))
