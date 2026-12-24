from __future__ import annotations

import json

from dryv.engine.contracts.semantic.composition.application import Application, Feature
from dryv.engine.contracts.semantic.composition.colors import normalise as normalise_colour
from dryv.engine.contracts.semantic.composition.colors import to_argb
from dryv.engine.contracts.semantic.composition.theme import (
    Theme,
    ThemeDimension,
    ThemeShadowValue,
    ThemeTokenAlias,
)
from dryv.engine.contracts.semantic.foundation.common import Note
from dryv.engine.contracts.semantic.foundation.groups import Group
from dryv.engine.modules.generation.context.models import ContextTypeRef

from . import structural_theme
from .application_navigation import project_connections, project_destinations, project_transitions
from .application_scope import active_application
from .lineage import project_lineage
from .links import project_semantic_link, semantic_link_source
from .models import (
    ProjectedCollection,
    ProjectedField,
    ProjectedNull,
    ProjectedObject,
    ProjectedScalar,
)
from .naming import NameProjector
from .requests import RequestedField, RequestedRoot, requested_children
from .session import ProjectionSession
from .session_error import ContextProjectionError


def _object(fields: list[ProjectedField]) -> ProjectedObject:
    return ProjectedObject(tuple(sorted(fields, key=lambda item: item.name)))


def _strings(values: list[str]) -> ProjectedCollection:
    return ProjectedCollection(tuple(ProjectedScalar(value) for value in values))


class StructuralContextProjector:
    def __init__(self, session: ProjectionSession, names: NameProjector) -> None:
        self.session = session
        self.names = names

    def project_application(
        self,
        request: RequestedRoot | RequestedField,
    ) -> ProjectedObject:
        key, source = active_application(self.session)
        return self._project_application(key, source, request)

    def project_group(
        self,
        request: RequestedRoot | RequestedField,
    ) -> ProjectedObject:
        ref = self._collector_group_ref()
        key = ref.removeprefix("#/groups/")
        source = self.session.ir.groups.get(key)
        if source is None:
            raise ContextProjectionError(
                "context.projection.group_missing",
                f"collector group {ref!r} is unavailable",
            )
        return self._project_group(key, source, request)

    def project_feature(
        self,
        request: RequestedRoot | RequestedField,
    ) -> ProjectedObject:
        ref = self._collector_feature_ref()
        key = ref.removeprefix("#/features/")
        source = self.session.ir.features.get(key)
        if source is None:
            raise ContextProjectionError(
                "context.projection.feature_missing",
                f"collector feature {ref!r} is unavailable",
            )
        return self._project_feature(key, source, request)

    def _collector_feature_ref(self) -> str:
        partition = self.session.artifact.partition
        if partition is None or partition.axis.kind != "feature":
            raise ContextProjectionError(
                "context.projection.feature_unavailable",
                "feature context requires a feature-partitioned invocation",
            )
        return partition.key

    def _collector_group_ref(self) -> str:
        partition = self.session.artifact.partition
        if partition is None:
            raise ContextProjectionError(
                "context.projection.group_unavailable",
                "group context requires a group/feature partition",
            )
        if partition.axis.kind == "scope":
            return "#/groups/" + partition.key.rsplit(".", 1)[0]
        if partition.axis.kind == "group":
            return partition.key
        if partition.axis.kind == "feature":
            feature_ref = partition.key
            key = feature_ref.removeprefix("#/features/")
            feature = self.session.ir.features.get(key)
            if feature is None:
                raise ContextProjectionError(
                    "context.projection.feature_missing",
                    f"collector feature {feature_ref!r} is unavailable",
                )
            return feature.group.ref
        raise ContextProjectionError(
            "context.projection.group_unavailable",
            "group context requires a group/feature partition",
        )

    def _metadata(
        self,
        *,
        id_value: str,
        name: str,
        description: str | None,
        tags: list[str] | None,
        roles: list[str] | None,
        notes: list[Note] | None,
        request: RequestedRoot | RequestedField,
        context_type: str,
    ) -> tuple[list[ProjectedField], set[str]]:
        fields: list[ProjectedField] = []
        handled: set[str] = set()
        explanation_values = notes
        for child in requested_children(request, ContextTypeRef(context_type)):
            if child.name == "id":
                fields.append(ProjectedField("id", ProjectedScalar(id_value)))
            elif child.name == "name":
                fields.append(ProjectedField("name", self.names.project(name, child)))
            elif child.name == "description":
                fields.append(
                    ProjectedField(
                        "description",
                        ProjectedNull() if description is None else ProjectedScalar(description),
                    )
                )
            elif child.name == "tags":
                fields.append(ProjectedField("tags", _strings(tags or [])))
            elif child.name == "roles":
                fields.append(ProjectedField("roles", _strings(roles or [])))
            elif child.name == "notes":
                items = []
                for explanation in explanation_values or []:
                    item_fields: list[ProjectedField] = []
                    for requested in child.children:
                        if requested.name == "kind":
                            item_fields.append(
                                ProjectedField("kind", ProjectedScalar(explanation.kind))
                            )
                        elif requested.name == "text":
                            item_fields.append(
                                ProjectedField("text", ProjectedScalar(explanation.text))
                            )
                    items.append(_object(item_fields))
                fields.append(ProjectedField("notes", ProjectedCollection(tuple(items))))
            else:
                continue
            handled.add(child.name)
        return fields, handled

    def _project_application(
        self,
        key: str,
        source: Application,
        request: RequestedRoot | RequestedField,
    ) -> ProjectedObject:
        children = requested_children(request, ContextTypeRef("application"))
        fields, handled = self._metadata(
            id_value=f"#/applications/{key}",
            name=key,
            description=source.description,
            tags=source.tags,
            roles=source.roles,
            notes=source.notes,
            request=request,
            context_type="application",
        )
        for child in children:
            if child.name in handled:
                continue
            if child.name == "group":
                fields.append(
                    ProjectedField(
                        "group",
                        ProjectedNull()
                        if source.group is None
                        else project_semantic_link(
                            semantic_link_source(source.group.ref), child, self.names
                        ),
                    )
                )
            elif child.name == "facets":
                fields.append(
                    ProjectedField(
                        "facets",
                        self._project_facets(
                            source.facets.http.root
                            if source.facets and source.facets.http
                            else None,
                            child,
                        ),
                    )
                )
            elif child.name == "theme":
                if source.theme is None:
                    fields.append(ProjectedField("theme", ProjectedNull()))
                else:
                    theme_key = source.theme.ref.removeprefix("#/themes/")
                    theme = self.session.ir.themes.get(theme_key)
                    if theme is None:
                        raise ContextProjectionError(
                            "context.projection.theme_missing",
                            f"application Theme {source.theme.ref!r} is unavailable",
                        )
                    fields.append(
                        ProjectedField(
                            "theme",
                            self._project_theme(theme_key, theme, child),
                        )
                    )
            elif child.name in {"provides", "consumes", "relays", "stores"}:
                fields.append(
                    ProjectedField(child.name, project_connections(source, child, self.names))
                )
            elif child.name == "destinations":
                fields.append(
                    ProjectedField("destinations", project_destinations(source, child, self.names))
                )
            elif child.name == "transitions":
                fields.append(
                    ProjectedField("transitions", project_transitions(source, child, self.names))
                )
            else:
                self._unsupported("ApplicationContext", child.name)
        return _object(fields)

    def _resolved_theme_value(self, theme: Theme, token_name: str) -> object:
        token = theme.tokens[token_name]
        value = token.value
        if isinstance(value, ThemeTokenAlias):
            return self._resolved_theme_value(theme, value.token)
        if isinstance(value, ThemeShadowValue):
            dumped = value.model_dump(mode="json", by_alias=True, exclude_none=True)
            dumped["color_hex"] = normalise_colour(value.color)
            dumped["color_argb"] = to_argb(value.color)
            return dumped
        if isinstance(value, ThemeDimension):
            return value.model_dump(mode="json", by_alias=True, exclude_none=True)
        if isinstance(value, tuple):
            return list(value)
        return value

    def _project_theme_token(
        self,
        theme: Theme,
        token_name: str,
        request: RequestedField,
    ) -> ProjectedObject:
        token = theme.tokens[token_name]
        fields: list[ProjectedField] = []
        for child in requested_children(request, ContextTypeRef("theme-token")):
            if child.name == "name":
                fields.append(ProjectedField("name", ProjectedScalar(token_name)))
            elif child.name == "kind":
                fields.append(ProjectedField("kind", ProjectedScalar(token.kind)))
            elif child.name == "hex":
                resolved = self._resolved_theme_value(theme, token_name)
                fields.append(
                    ProjectedField(
                        "hex",
                        ProjectedScalar(normalise_colour(resolved))
                        if token.kind == "color" and isinstance(resolved, str)
                        else ProjectedNull(),
                    )
                )
            elif child.name == "argb":
                resolved = self._resolved_theme_value(theme, token_name)
                fields.append(
                    ProjectedField(
                        "argb",
                        ProjectedScalar(to_argb(resolved))
                        if token.kind == "color" and isinstance(resolved, str)
                        else ProjectedNull(),
                    )
                )
            elif child.name == "value_json":
                fields.append(
                    ProjectedField(
                        "value_json",
                        ProjectedScalar(
                            json.dumps(
                                self._resolved_theme_value(theme, token_name),
                                sort_keys=True,
                                separators=(",", ":"),
                            )
                        ),
                    )
                )
            else:
                self._unsupported("ThemeTokenContext", child.name)
        return _object(fields)

    def _project_theme_role(
        self,
        theme: Theme,
        role: str,
        token_name: str,
        request: RequestedField,
    ) -> ProjectedObject:
        fields: list[ProjectedField] = []
        for child in requested_children(request, ContextTypeRef("theme-role")):
            if child.name == "role":
                fields.append(ProjectedField("role", ProjectedScalar(role)))
            elif child.name == "token":
                fields.append(
                    ProjectedField(
                        "token",
                        self._project_theme_token(theme, token_name, child),
                    )
                )
            else:
                self._unsupported("ThemeRoleContext", child.name)
        return _object(fields)

    def _project_theme(
        self,
        key: str,
        source: Theme,
        request: RequestedField,
    ) -> ProjectedObject:
        return structural_theme._project_theme(self, key, source, request)

    def _project_group(
        self,
        key: str,
        source: Group,
        request: RequestedRoot | RequestedField,
    ) -> ProjectedObject:
        children = requested_children(request, ContextTypeRef("group"))
        fields, handled = self._metadata(
            id_value=f"#/groups/{key}",
            name=key,
            description=source.description,
            tags=source.tags,
            roles=source.roles,
            notes=source.notes,
            request=request,
            context_type="group",
        )
        for child in children:
            if child.name in handled:
                continue
            if child.name in ("extends", "lineage"):
                if line := project_lineage(self.session, self.names, f"#/groups/{key}", child):
                    fields.append(line)
            elif child.name == "parent":
                fields.append(
                    ProjectedField(
                        "parent",
                        ProjectedNull()
                        if source.parent is None
                        else project_semantic_link(
                            semantic_link_source(source.parent.ref), child, self.names
                        ),
                    )
                )
            elif child.name == "facets":
                fields.append(
                    ProjectedField(
                        "facets",
                        self._project_facets(
                            source.facets.http.root
                            if source.facets and source.facets.http
                            else None,
                            child,
                        ),
                    )
                )
            else:
                self._unsupported("GroupContext", child.name)
        return _object(fields)

    def _project_feature(
        self,
        key: str,
        source: Feature,
        request: RequestedRoot | RequestedField,
    ) -> ProjectedObject:
        children = requested_children(request, ContextTypeRef("feature"))
        fields, handled = self._metadata(
            id_value=f"#/features/{key}",
            name=key,
            description=source.description,
            tags=source.tags,
            roles=source.roles,
            notes=source.notes,
            request=request,
            context_type="feature",
        )
        for child in children:
            if child.name in handled:
                continue
            if child.name in ("extends", "lineage"):
                if line := project_lineage(self.session, self.names, f"#/features/{key}", child):
                    fields.append(line)
            elif child.name == "module_scope":
                scope = source.module_scope
                fields.append(
                    ProjectedField(
                        "module_scope",
                        self.names.project(f"{source.group.ref.rsplit('/', 1)[-1]}.{scope}", child)
                        if scope
                        else ProjectedNull(),
                    )
                )
            elif child.name == "group":
                fields.append(
                    ProjectedField(
                        "group",
                        project_semantic_link(
                            semantic_link_source(source.group.ref), child, self.names
                        ),
                    )
                )
            else:
                self._unsupported("FeatureContext", child.name)
        return _object(fields)

    def _project_facets(
        self,
        http_root: str | None,
        request: RequestedField,
    ) -> ProjectedObject:
        fields: list[ProjectedField] = []
        for child in requested_children(request, ContextTypeRef("structural-facets")):
            if child.name != "http":
                self._unsupported("StructuralFacetsContext", child.name)
            http_fields: list[ProjectedField] = []
            for requested in requested_children(child, ContextTypeRef("http-scope-facet")):
                if requested.name == "root":
                    http_fields.append(
                        ProjectedField(
                            "root",
                            ProjectedNull() if http_root is None else ProjectedScalar(http_root),
                        )
                    )
            fields.append(ProjectedField("http", _object(http_fields)))
        return _object(fields)

    def _unsupported(self, context: str, field: str) -> None:
        raise ContextProjectionError(
            "context.projection.unsupported",
            f"{context} field {field!r} is unsupported",
        )
