from __future__ import annotations

from typing import TYPE_CHECKING

from dryv.engine.contracts.semantic.composition.theme import (
    Theme,
)
from dryv.engine.modules.generation.context.models import ContextTypeRef

from .models import (
    ProjectedCollection,
    ProjectedField,
    ProjectedNull,
    ProjectedObject,
    ProjectedScalar,
)
from .requests import RequestedField, requested_children

if TYPE_CHECKING:
    from .structural import StructuralContextProjector


def _object(fields: list[ProjectedField]) -> ProjectedObject:
    return ProjectedObject(tuple(sorted(fields, key=lambda item: item.name)))


def _strings(values: list[str]) -> ProjectedCollection:
    return ProjectedCollection(tuple(ProjectedScalar(value) for value in values))


def _project_theme(
    self: StructuralContextProjector,
    key: str,
    source: Theme,
    request: RequestedField,
) -> ProjectedObject:
    fields: list[ProjectedField] = []
    for child in requested_children(request, ContextTypeRef("theme")):
        if child.name == "id":
            fields.append(ProjectedField("id", ProjectedScalar(f"#/themes/{key}")))
        elif child.name == "name":
            fields.append(ProjectedField("name", self.names.project(key, child)))
        elif child.name == "description":
            fields.append(
                ProjectedField(
                    "description",
                    ProjectedNull()
                    if source.description is None
                    else ProjectedScalar(source.description),
                )
            )
        elif child.name == "tokens":
            fields.append(
                ProjectedField(
                    "tokens",
                    ProjectedCollection(
                        tuple(
                            self._project_theme_token(source, name, child)
                            for name in sorted(source.tokens)
                        )
                    ),
                )
            )
        elif child.name == "roles":
            fields.append(
                ProjectedField(
                    "roles",
                    ProjectedCollection(
                        tuple(
                            self._project_theme_role(source, role, reference.token, child)
                            for role, reference in sorted(source.roles.items())
                        )
                    ),
                )
            )
        elif child.name == "modes":
            modes = []
            for mode_name, mode in sorted(source.modes.items()):
                mode_fields: list[ProjectedField] = []
                for requested in requested_children(child, ContextTypeRef("theme-mode")):
                    if requested.name == "name":
                        mode_fields.append(ProjectedField("name", ProjectedScalar(mode_name)))
                    elif requested.name in {"color_scheme", "contrast", "density"}:
                        value = getattr(mode, requested.name)
                        mode_fields.append(
                            ProjectedField(
                                requested.name,
                                ProjectedNull() if value is None else ProjectedScalar(value),
                            )
                        )
                    elif requested.name == "roles":
                        mode_fields.append(
                            ProjectedField(
                                "roles",
                                ProjectedCollection(
                                    tuple(
                                        self._project_theme_role(
                                            source, role, reference.token, requested
                                        )
                                        for role, reference in sorted(mode.roles.items())
                                    )
                                ),
                            )
                        )
                    else:
                        self._unsupported("ThemeModeContext", requested.name)
                modes.append(_object(mode_fields))
            fields.append(ProjectedField("modes", ProjectedCollection(tuple(modes))))
        else:
            self._unsupported("ThemeContext", child.name)
    return _object(fields)
