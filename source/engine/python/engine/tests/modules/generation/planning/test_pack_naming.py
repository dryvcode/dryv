from __future__ import annotations

from dryv.engine.modules.generation.planning.resolution.naming import NameVariants, name_variants


def test_name_variants_are_explicit_typed_planning_data() -> None:
    names = name_variants("UsersDomain.UserAPIKey")

    assert isinstance(names, NameVariants)
    assert names.raw == "UserAPIKey"
    assert names.local == "UserAPIKey"
    assert names.qualified == "UsersDomain.UserAPIKey"
    assert names.group == "UsersDomain"
    assert names.group_camel == "usersDomain"
    assert names.group_pascal == "UsersDomain"
    assert names.group_snake == "users_domain"
    assert names.group_kebab == "users-domain"
    assert names.group_constant == "USERS_DOMAIN"
    assert names.group_title == "Users Domain"
    assert names.camel == "userApiKey"
    assert names.pascal == "UserApiKey"
    assert names.snake == "user_api_key"
    assert names.kebab == "user-api-key"
    assert names.constant == "USER_API_KEY"
    assert names.title == "User Api Key"


def test_derived_properties_retain_the_family_for_generated_identifiers() -> None:
    from dryv.engine.modules.generation.planning.resolution.naming import name_variant

    for family in ("Text", "Name"):
        value = f"org.shared.{family}.short"
        owner = "#/groups/org.shared"
        names = name_variants(value, owner)
        assert names.pascal == name_variant(value, "pascal", owner) == f"{family}Short"
        assert names.local == names.raw == "short"
        assert names.qualified == value
        assert names.snake == f"{family.lower()}_short"
