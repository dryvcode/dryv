from __future__ import annotations

from dryv.engine.contracts.generation.templates import (
    ContextRequirementSet,
    ExactContextRequirement,
    SubtreeContextRequirement,
)
from dryv.engine.modules.generation.context.models import ContextTypeRef
from dryv.engine.modules.generation.context.projection import (
    ProjectedCollection,
    ProjectedField,
    ProjectedNull,
    ProjectedObject,
    ProjectedScalar,
    ProjectionCacheKey,
    ProjectionState,
    RequestedField,
    compile_request_tree,
    object_to_json,
    requested_children,
)
from dryv.engine.modules.generation.context.projection.session_error import ContextProjectionError
from dryv.engine.modules.generation.templates.paths import (
    InvocationEnvelope,
    validate_requirements,
)


def test_request_tree_merges_container_and_collection_traversal() -> None:
    validated = validate_requirements(
        ContextRequirementSet(
            exact=(
                ExactContextRequirement(path="schema.fields"),
                ExactContextRequirement(path="schema.fields[].name.camel"),
            )
        ),
        InvocationEnvelope(subject="schema", scope="each"),
    )

    tree = compile_request_tree(validated)
    schema = tree.root("schema")
    assert schema is not None
    fields = schema.child("fields")
    assert fields is not None
    assert fields.collection is True
    assert fields.requested is True
    name = fields.child("name")
    assert name is not None
    assert name.child("camel") is not None


def test_request_tree_preserves_bounded_subtree_marker() -> None:
    validated = validate_requirements(
        ContextRequirementSet(
            subtree=(
                SubtreeContextRequirement(
                    path="schema.fields[].value",
                    reason="dynamic access",
                ),
            )
        ),
        InvocationEnvelope(subject="schema", scope="each"),
    )

    tree = compile_request_tree(validated)
    schema = tree.root("schema")
    assert schema is not None
    fields = schema.child("fields")
    assert fields is not None
    value = fields.child("value")
    assert value is not None
    assert value.subtree is True


def test_projected_values_serialize_only_explicit_fields() -> None:
    projected = ProjectedObject(
        (
            ProjectedField("empty", ProjectedCollection()),
            ProjectedField("missing", ProjectedNull()),
            ProjectedField(
                "schema",
                ProjectedObject((ProjectedField("name", ProjectedScalar("User")),)),
            ),
        )
    )

    assert object_to_json(projected) == {
        "empty": [],
        "missing": None,
        "schema": {"name": "User"},
    }


def test_subtree_expansion_stops_at_full_context_boundaries() -> None:
    validated = validate_requirements(
        ContextRequirementSet(
            subtree=(
                SubtreeContextRequirement(
                    path="schema.fields[].value",
                    reason="dynamic access",
                ),
            )
        ),
        InvocationEnvelope(subject="schema", scope="each"),
    )
    tree = compile_request_tree(validated)
    schema = tree.root("schema")
    assert schema is not None
    fields = schema.child("fields")
    assert fields is not None
    value = fields.child("value")
    assert value is not None

    expanded = requested_children(value, validated.paths[0].targets[0])
    assert {item.name for item in expanded} == {
        "generated",
        "geometry",
        "is",
        "kind",
        "property",
        "schema",
    }
    property_branch = next(item for item in expanded if item.name == "property")
    schema_branch = next(item for item in expanded if item.name == "schema")
    assert property_branch.children == ()
    assert schema_branch.children == ()


def test_bounded_subtree_expands_semantic_links_but_not_full_contexts() -> None:
    validated = validate_requirements(
        ContextRequirementSet(
            subtree=(
                SubtreeContextRequirement(
                    path="application",
                    reason="dynamic access",
                ),
            )
        ),
        InvocationEnvelope(),
    )

    tree = compile_request_tree(validated)
    application = tree.root("application")
    assert application is not None
    expanded = requested_children(application, ContextTypeRef("application"))
    group = next(item for item in expanded if item.name == "group")
    assert {item.name for item in group.children} == {"id", "name", "subject"}
    name = next(item for item in group.children if item.name == "name")
    assert {item.name for item in name.children} == {
        "camel",
        "constant",
        "kebab",
        "local",
        "pascal",
        "qualified",
        "raw",
        "snake",
        "title",
    }


def test_projection_state_memoizes_and_bounds_recursive_resolution() -> None:
    request = RequestedField(
        name="schema",
        collection=False,
        requested=True,
        subtree=False,
        children=(),
    )
    key = ProjectionCacheKey("schema", "#/schemas/User", request)
    state = ProjectionState()
    calls = 0

    def resolve_once() -> ProjectedObject:
        nonlocal calls
        calls += 1
        return ProjectedObject((ProjectedField("id", ProjectedScalar("User")),))

    first = state.resolve(key, resolve_once)
    second = state.resolve(key, resolve_once)
    assert first == second
    assert calls == 1

    recursive_state = ProjectionState()

    def recurse() -> ProjectedObject:
        return recursive_state.resolve(key, recurse)

    try:
        recursive_state.resolve(key, recurse)
    except ContextProjectionError as exc:
        assert exc.code == "context.resolution.bounded"
    else:
        raise AssertionError("recursive projection should be bounded")


def test_recursive_value_subtree_follows_concrete_child_variants() -> None:
    request = RequestedField(
        name="values", collection=False, requested=True, subtree=True, children=()
    )
    for _ in range(3):
        fields = requested_children(request, ContextTypeRef("array-type"))
        request = next(child for child in fields if child.name == "items")
    leaf = requested_children(request, ContextTypeRef("primitive-type"))
    assert {field.name for field in leaf} == {"kind", "name"}
