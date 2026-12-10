"""Property families resolve complete immutable contracts, without field usage semantics."""

from typing import assert_type

import pytest

from dryv.author import dryv
from dryv.author.contracts import NumberPropertyState, StringPropertyState
from dryv.author.property import Property
from dryv.author.schema import Field, Schema


def test_family_base_derived_bounds_and_field_types() -> None:
    shared = dryv.Group("shared")

    @shared.property("Name")
    class Name(Property[str]):
        base = Property.string().length(min=1, max=100)
        allowEmpty = base.derive().length(min=0)
        unlimited = base.derive().length(max=None)

    @shared.property("Count")
    class Count(Property[int]):
        base = Property.integer().range(min=0, max=100)
        positive = base.derive().range(min=1)

    @shared.schema("Profile")
    class Profile(Schema):
        name = Field(Name)
        nickname = Field(Name.allowEmpty).optional()
        previous = Field(Name).nullable()
        quantity = Field(Count.positive)

    assert_type(Profile.name, Field[str])
    assert_type(Profile.nickname, Field[str])
    assert_type(Profile.previous, Field[str | None])
    assert_type(Profile.quantity, Field[int])
    app = dryv.App("families").groups(shared)
    first = app.snapshot()
    assert app.snapshot() == first
    states = {item.name: item.state for item in first.declarations}
    base, alternative, unlimited = (
        states["Name"],
        states["Name.allowEmpty"],
        states["Name.unlimited"],
    )
    assert isinstance(base, StringPropertyState) and base.length is not None
    assert isinstance(alternative, StringPropertyState) and alternative.length is not None
    assert isinstance(unlimited, StringPropertyState) and unlimited.length is not None
    assert (base.length.min, base.length.max) == (1, 100)
    assert (alternative.length.min, alternative.length.max) == (0, 100)
    assert (unlimited.length.min, unlimited.length.max) == (1, None)
    positive = states["Count.positive"]
    assert isinstance(positive, NumberPropertyState) and positive.range is not None
    assert (positive.range.min, positive.range.max) == (1, 100)


def test_derive_is_immutable_and_rejects_conflicting_resolved_bounds() -> None:
    base = Property.string().length(min=1, max=10)
    alternative = base.derive().length(min=0)
    assert base.declaration.to_state() != alternative.declaration.to_state()
    with pytest.raises(dryv.AuthoringError, match=r"min.*max"):
        base.derive().length(min=11)
    exact = Property.string().length(exact=4)
    with pytest.raises(dryv.AuthoringError, match="exact"):
        exact.derive().length(min=1)
    assert exact.derive().length(exact=None, min=1).declaration.to_state() is not None


def test_explicit_variant_identity_and_feature_ownership() -> None:
    group = dryv.Group("shared")
    feature = group.feature("Names")

    @feature.property("Name")
    class Name(Property[str]):
        base = Property.string()
        short = base.derive(name="ShortName").length(max=20)

    items = dryv.App("names").groups(group).snapshot().declarations
    assert {item.name for item in items} == {"Names", "Name", "ShortName"}
    assert Name.short.ref.ref().identity is not Name.base.ref.ref().identity


def test_normalization_pattern_and_bound_clearing_preserve_other_settings() -> None:
    from dryv.author.property import Normalize

    base = (
        Property.string()
        .normalize(Normalize.trim())
        .length(min=1, max=100)
        .pattern(starts=("A",), ends=("Z",))
    )
    alternative = base.derive().pattern(starts=None).length(min=None).normalize(None)
    original, changed = base.declaration.to_state(), alternative.declaration.to_state()
    assert isinstance(original, StringPropertyState) and original.pattern is not None
    assert isinstance(changed, StringPropertyState) and changed.pattern is not None
    assert original.normalization is not None and original.pattern.starts == ("A",)
    assert changed.normalization is None and changed.pattern.starts is None
    assert changed.pattern.ends == ("Z",)
    assert changed.length is not None and (changed.length.min, changed.length.max) == (None, 100)
    cleared = alternative.pattern(ends=None).length(max=None).declaration.to_state()
    assert isinstance(cleared, StringPropertyState)
    assert cleared.pattern is None and cleared.length is None
    number = Property.integer().range(min=0, max=10)
    bounds = number.derive().range(min=None).declaration.to_state()
    assert isinstance(bounds, NumberPropertyState) and bounds.range is not None
    assert bounds.range.min is None and bounds.range.max == 10


def test_invalid_families_do_not_partially_register_and_can_recover() -> None:
    group = dryv.Group("families")

    class Missing(Property[str]):
        pass

    with pytest.raises(dryv.AuthoringError, match="base"):
        group.property("Missing")(Missing)

    class Independent(Property[str]):
        base = Property.string()
        other = Property.string()

    with pytest.raises(dryv.AuthoringError, match="derive"):
        group.property("Independent")(Independent)

    class Duplicate(Property[str]):
        base = Property.string()
        first = base.derive(name="Repeated")
        second = base.derive(name="Repeated")

    with pytest.raises(dryv.AuthoringError, match="duplicate"):
        group.property("Duplicate")(Duplicate)
    assert dryv.App("empty").groups(group).snapshot().declarations == ()

    @group.property("Valid")
    class Valid(Property[str]):
        base = Property.string()

    first, second = dryv.App("first").groups(group), dryv.App("second").groups(group)
    assert first.snapshot().declarations == second.snapshot().declarations
    with pytest.raises(dryv.AuthoringError, match="reused"):
        dryv.Group("other").property("Valid")(Valid)


def test_member_reuse_inheritance_and_unregistered_families_are_rejected() -> None:
    group = dryv.Group("families")

    class Reused(Property[str]):
        base = Property.string()
        first = base.derive()
        second = first

    with pytest.raises(dryv.AuthoringError, match="reused"):
        group.property("Reused")(Reused)

    class Base(Property[str]):
        base = Property.string()

    with pytest.raises(dryv.AuthoringError, match="registered"):
        Field(Base)

    class Child(Base):
        pass

    with pytest.raises(dryv.AuthoringError, match="inheritance"):
        group.property("Child")(Child)

    class Mixin:
        pass

    class Multiple(Property[str], Mixin):
        base = Property.string()

    with pytest.raises(dryv.AuthoringError, match="direct"):
        group.property("Multiple")(Multiple)


def test_family_name_collisions_are_atomic_and_keep_existing_declarations() -> None:
    group = dryv.Group("families")
    group.property("Name.allowEmpty", Property.string())

    class Name(Property[str]):
        base = Property.string()
        allowEmpty = base.derive()

    with pytest.raises(dryv.AuthoringError, match="duplicate"):
        group.property("Name")(Name)
    assert [item.name for item in dryv.App("existing").groups(group).snapshot().declarations] == [
        "Name.allowEmpty"
    ]


def test_text_only_normalization_and_facade_exports() -> None:
    from dryv.author import Normalize
    from dryv.author.property import Normalize as DomainNormalize

    assert Normalize is DomainNormalize is dryv.Normalize
    with pytest.raises(dryv.AuthoringError, match="text property"):
        Property.string.uuid().normalize(Normalize.trim())


def test_untyped_incompatible_base_and_invalid_normalization_are_rejected() -> None:
    from typing import cast

    from dryv.author.contracts.foundation.normalization import StringNormalizationState
    from dryv.author.modules.foundation.values import PropertySpec

    class Wrong(Property[int]):
        base = cast(PropertySpec[int], Property.string())

    with pytest.raises(dryv.AuthoringError, match="incompatible"):
        dryv.Group("invalid").property("Wrong")(Wrong)
    with pytest.raises(dryv.AuthoringError, match=r"Normalize\.trim"):
        Property.string().normalize(cast(StringNormalizationState, object()))


def test_family_decorator_preserves_identity_and_feature_state() -> None:
    group = dryv.Group("shared")
    feature = group.feature("Names")

    class Name(Property[str]):
        base = Property.string()
        short = base.derive().length(max=20)

    assert feature.property("Name")(Name) is Name
    states = dryv.App("identity").groups(group).snapshot().declarations
    owner = next(item for item in states if item.name == "Names")
    for item in states:
        if isinstance(item.state, StringPropertyState):
            assert item.state.feature is not None
            assert item.state.feature.identity is owner.identity
