from __future__ import annotations

from pathlib import Path

import pytest
from dryv.author import dryv
from dryv.author.modules.composition.composition import dryv as native_dryv
from dryv.author.modules.foundation.core import AuthoringError as native_AuthoringError
from dryv.author.modules.foundation.properties import CompositeProperty
from dryv.author.modules.foundation.properties import TypeParameter as OfficialParameter
from dryv.author.modules.foundation.properties import prop as native_prop
from dryv.author.modules.schema.schemas import field as native_field
from dryv.compiler.modules.lowering import compile_ir
from dryv.engine.modules.semantic.serialization import semantic_ir_digest

from tests.support.compilation import typescript_example


def test_advanced_properties_match_independent_official_declarations() -> None:
    group = dryv.Group("advanced")
    text = group.property("Text", dryv.Property.string())
    count = group.property("Count", dryv.Property.number.uint16())

    class Address(dryv.Composite):
        street = dryv.Field(text)
        number = dryv.Field(count).optional()

    group.property("Address", dryv.Property.composite(Address))
    group.property("Labels", dryv.Property.record(text, count))
    group.property("Pair", dryv.Property.tuple(text, count))
    group.property("Created", dryv.Property.temporal.instant().precision("millisecond").past())
    actual = compile_ir(dryv.App("advanced").groups(group).snapshot())

    official = native_dryv.group("advanced")
    values = official.properties(
        {"Text": native_prop.string(), "Count": native_prop.number.uint16()}
    )
    official.properties(
        {
            "Address": native_prop.composite(
                {
                    "street": native_field(values.Text),
                    "number": native_field(values.Count).optional(),
                }
            ),
            "Labels": native_prop.record(values.Text, values.Count),
            "Pair": native_prop.tuple(values.Text, values.Count),
            "Created": native_prop.temporal.instant().precision("millisecond").past(),
        }
    )
    expected = compile_ir(native_dryv.app("advanced").groups(official).snapshot())
    assert semantic_ir_digest(actual) == semantic_ir_digest(expected)


def test_generic_arity_and_unbound_parameters_are_author_errors() -> None:
    from dryv.author.type import Parameter, Type

    group = dryv.Group("generic")
    text = group.property("Text", dryv.Property.string())
    item = Parameter("T")
    other = Parameter("Other")
    with pytest.raises(native_AuthoringError, match="undeclared"):
        group.generic("Bad", parameters=(item,), body=Type.parameter(other).array())
    generic = group.generic(
        "List", parameters=(item,), body=Type.object({"items": Type.parameter(item).array()})
    )
    with pytest.raises(native_AuthoringError, match="every parameter"):
        generic.apply()
    with pytest.raises(native_AuthoringError, match="every parameter"):
        generic.apply(Type.parameter(item))
    group.property("TextList", generic.apply(Type.ref(text)))
    actual = compile_ir(dryv.App("generic").groups(group).snapshot())
    official = native_dryv.group("generic")
    values = official.properties({"Text": native_prop.string()})

    # The official callback defines T; field arrays in the generic body encode the same type.
    def page(parameter: OfficialParameter) -> CompositeProperty:
        return native_prop.composite({"items": native_field(parameter).array()})

    definition = native_prop.generic.define(page)
    registered = official.properties({"List": definition})
    official.properties({"TextList": native_prop.generic.apply(registered.List, (values.Text,))})
    expected = compile_ir(native_dryv.app("generic").groups(official).snapshot())
    assert semantic_ir_digest(actual) == semantic_ir_digest(expected)


def test_explicit_null_default_presence_survives_authored_capture() -> None:
    group = dryv.Group("null_defaults")
    text = group.property("Text", dryv.Property.string())
    explicit = dryv.Field(text).nullable().default(None).spec.to_state()
    omitted = dryv.Field(text).nullable().spec.to_state()
    assert explicit.default_present and explicit.default is None
    assert not omitted.default_present and omitted.default is None


def test_tuple_arities_match_independent_typescript(tmp_path: Path) -> None:
    import sys

    from dryv.compiler.modules.execution.project import capture_author_entrypoint

    source = tmp_path / "author.py"
    source.write_text(
        "from dryv.author import dryv\n"
        "group = dryv.group('tuples')\n"
        "Text = group.property('Text', dryv.Property.string())\n"
        "Count = group.property('Count', dryv.Property.integer())\n"
        "group.property('Single', dryv.Property.tuple(Text))\n"
        "group.property('Pair', dryv.Property.tuple(Text, Count))\n"
        "group.property('Larger', dryv.Property.tuple(Text, Count, Text, Count, Text))\n"
        "@group.schema('Batch')\n"
        "class Batch(dryv.Schema):\n"
        "    ranged = dryv.Field(Text).array(min=1, max=5)\n"
        "    pair = dryv.Field(Text).array(2)\n"
        "app = dryv.App('tuples').groups(group)\n"
    )
    actual = compile_ir(
        capture_author_entrypoint(str(source), python_executable=sys.executable).state
    )
    parity = tmp_path / "typescript"
    parity.mkdir()
    expected = typescript_example(parity, "tuples")
    assert semantic_ir_digest(actual) == semantic_ir_digest(expected)


def test_money_units_preserve_value_types_and_match_typescript(tmp_path: Path) -> None:
    domain = dryv.Group("money")
    domain.property("Amount", dryv.Property.number())
    domain.property("Price", dryv.Property.number.money(currency="KES", precision=18, scale=2))
    domain.property("Cents", dryv.Property.number.money(currency="KES", minor_units=True))
    domain.property("Rating", dryv.Property.number.rating(min=1, max=10))
    actual = compile_ir(dryv.App("money").groups(domain).snapshot())
    assert semantic_ir_digest(actual) == semantic_ir_digest(typescript_example(tmp_path, "money"))
    with pytest.raises(dryv.AuthoringError, match="ISO 4217"):
        dryv.Property.number.money(currency="kes", minor_units=True)


def test_composite_rules_keep_their_distinct_canonical_contract(tmp_path: Path) -> None:
    domain = dryv.Group("compositerules")
    text = domain.property("Text", dryv.Property.string())
    valid = domain.expression("Valid", dryv.expression.value(True))

    class Address(dryv.Composite):
        street = dryv.Field(text)

    domain.property("Address", dryv.Property.composite(Address, invariants=(valid,)))
    actual = compile_ir(dryv.App("compositerules").groups(domain).snapshot())
    assert semantic_ir_digest(actual) == semantic_ir_digest(
        typescript_example(tmp_path, "compositerules")
    )

    class Invalid(dryv.Composite):
        street = dryv.Field(text)

        @classmethod
        def invariants(cls) -> tuple[dryv.Invariant, ...]:
            return (dryv.Invariant("Ignored", valid, message="Do not discard this"),)

    with pytest.raises(dryv.AuthoringError, match="Composite invariants use expression handles"):
        dryv.Property.composite(Invalid)


def test_union_variants_and_generic_union_bodies_match_typescript(tmp_path: Path) -> None:
    from dryv.author.property import Variant
    from dryv.author.type import Parameter, Type

    domain = dryv.Group("uniontypes")
    address_kind = domain.property("AddressKind", dryv.Property.literal("address"))
    email_kind = domain.property("EmailKind", dryv.Property.literal("email"))
    pickup_kind = domain.property("PickupKind", dryv.Property.literal("pickup"))
    text = domain.property("Text", dryv.Property.string())

    class Address(dryv.Composite):
        kind = dryv.Field(address_kind)
        value = dryv.Field(text)

    class Email(dryv.Composite):
        kind = dryv.Field(email_kind)
        value = dryv.Field(text)

    class Pickup(dryv.Composite):
        kind = dryv.Field(pickup_kind)
        value = dryv.Field(text)

    address = domain.property("Address", dryv.Property.composite(Address))
    email = domain.property("Email", dryv.Property.composite(Email))
    pickup = domain.property("Pickup", dryv.Property.composite(Pickup))
    domain.property(
        "Destination",
        dryv.Property.union(
            discriminant="kind",
            members=(
                Variant("address", address),
                Variant("email", email),
                Variant("pickup", pickup),
            ),
        ),
    )
    missing = domain.property("Missing", dryv.Property.literal("missing"))
    item = Parameter("T")
    maybe = domain.generic(
        "Maybe", parameters=(item,), body=Type.union(Type.parameter(item), Type.ref(missing))
    )
    domain.property("MaybeText", maybe.apply(Type.ref(text)))
    actual = compile_ir(dryv.App("uniontypes").groups(domain).snapshot())
    assert semantic_ir_digest(actual) == semantic_ir_digest(
        typescript_example(tmp_path, "uniontypes")
    )
    with pytest.raises(dryv.AuthoringError, match="distinct"):
        dryv.Property.union(
            discriminant="kind", members=(Variant("same", address), Variant("same", email))
        )
