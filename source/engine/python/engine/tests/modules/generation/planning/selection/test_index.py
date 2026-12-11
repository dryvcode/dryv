from __future__ import annotations

from dryv.engine.contracts.semantic import (
    DryvIR,
    Feature,
    FeatureRef,
    Group,
    Info,
    OperationPortRef,
    PresentPart,
    PresentSource,
    Schema,
    View,
)
from dryv.engine.contracts.semantic.foundation.refs import GroupRef
from dryv.engine.modules.generation.planning.models import SubjectIdentity
from dryv.engine.modules.generation.planning.selection import build_semantic_indexes

_USERS = GroupRef(ref="#/groups/users")
_USERS_FEATURE = FeatureRef(ref="#/features/users")


def _base_ir() -> DryvIR:
    return DryvIR(
        version="dryv.ir/v1alpha1",
        key="demo",
        info=Info(title="Demo", version="1"),
        groups={"users": Group()},
        schemas={
            "User": Schema(group=_USERS, feature=_USERS_FEATURE),
            "Audit": Schema(group=_USERS),
        },
        views={
            "UserView": View(
                group=_USERS,
                feature=_USERS_FEATURE,
                parts={
                    "form": PresentPart(
                        source=PresentSource(
                            port=OperationPortRef(
                                ref="#/operations/RenderUser",
                                direction="output",
                            )
                        )
                    )
                },
            )
        },
        features={
            "users": Feature(group=_USERS),
        },
    )


def test_selection_index_builds_inverse_feature_and_group_ownership() -> None:
    indexes = build_semantic_indexes(_base_ir())

    user = SubjectIdentity(subject="schema", ref="#/schemas/User")
    part = SubjectIdentity(
        subject="view.part",
        ref="#/views/UserView",
        part="form",
    )

    assert indexes.ownership.feature_for(user) == "#/features/users"
    assert indexes.ownership.group_for(user) == "#/groups/users"
    assert indexes.ownership.feature_for(part) == "#/features/users"
    assert indexes.ownership.group_for(part) == "#/groups/users"
    assert indexes.selection.resolve(part).identity.part == "form"


def test_declaration_without_feature_is_owned_by_its_group() -> None:
    indexes = build_semantic_indexes(_base_ir())
    audit = SubjectIdentity(subject="schema", ref="#/schemas/Audit")

    assert indexes.ownership.feature_for(audit) is None
    assert indexes.ownership.group_for(audit) == "#/groups/users"
