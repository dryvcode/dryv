from __future__ import annotations

from dryv.engine.modules.generation.context import METADATA_ROOTS, MetadataRootDefinition


def _root(name: str) -> MetadataRootDefinition:
    return next(definition for definition in METADATA_ROOTS if definition.root.dotted == name)


def test_file_root_is_only_for_rendered_files() -> None:
    definition = _root("file")

    assert definition.context_type.key == "file"
    assert definition.availability == ("rendered-file",)


def test_pack_root_is_available_to_all_active_pack_invocations() -> None:
    definition = _root("pack")

    assert definition.context_type.key == "pack"
    assert definition.availability == ("all-invocations",)


def test_application_is_globally_requestable_but_demand_resolved() -> None:
    definition = _root("application")

    assert definition.context_type.key == "application"
    assert definition.availability == ("all-invocations", "global-demand")


def test_collectors_are_envelope_metadata_not_selection_subjects() -> None:
    group = _root("group")
    feature = _root("feature")

    assert group.availability == ("collects-group", "collects-feature", "collects-scope")
    assert _root("scope").availability == ("collects-scope",)
    assert feature.availability == ("collects-feature",)


def test_metadata_context_types_have_explicit_provider_provenance() -> None:
    from dryv.engine.modules.generation.context import CONTEXT_TYPE_BY_KEY

    application = CONTEXT_TYPE_BY_KEY["application"]
    group = CONTEXT_TYPE_BY_KEY["group"]
    feature = CONTEXT_TYPE_BY_KEY["feature"]

    assert application.provider == "application"
    assert application.source == "runtime-ir"
    assert group.provider == "ownership"
    assert group.source == "mixed"
    assert feature.provider == "ownership"
    assert feature.source == "mixed"
