from __future__ import annotations

from dryv.engine.contracts.semantic.behavior.operations import Operation
from dryv.engine.contracts.semantic.interfaces.facets import (
    BodyInput,
    CookieInput,
    DailySchedule,
    FormInput,
    HeaderInput,
    HttpFacet,
    HttpInputBinding,
    IntervalSchedule,
    MultipartInput,
    PathInput,
    QueryInput,
    ScheduleFacet,
    WebSocketFacet,
)
from dryv.engine.modules.generation.context.models import ContextTypeRef
from dryv.engine.modules.generation.planning.models import SubjectIdentity
from dryv.engine.modules.semantic.operations import body_is_input

from .application_scope import operation_application
from .behavior_base import _object, _optional
from .behavior_http_paths import http_path_segments, join_http_paths
from .behavior_operation_credentials import project_credential, project_issue
from .behavior_operation_responses import BehaviorOperationResponseProjector, success_status
from .behavior_operation_rpc import project_rpc
from .classification import project_flags
from .facet_metadata import facet_metadata_field
from .links import project_semantic_link, semantic_link_source
from .models import (
    ProjectedCollection,
    ProjectedField,
    ProjectedNull,
    ProjectedObject,
    ProjectedScalar,
    ProjectedValue,
)
from .requests import RequestedField, requested_children
from .session_error import ContextProjectionError


class BehaviorOperationFacetProjector(BehaviorOperationResponseProjector):
    def _project_operation_facets(
        self,
        identity: SubjectIdentity,
        source: Operation,
        request: RequestedField,
    ) -> ProjectedObject:
        facets = source.facets
        http = [] if facets.http is None else [facets.http]
        websocket = [] if facets.websocket is None else [facets.websocket]
        schedule = [] if facets.schedule is None else [facets.schedule]
        fields: list[ProjectedField] = []
        for child in requested_children(request, ContextTypeRef("operation-facets")):
            if child.name == "http":
                fields.append(
                    ProjectedField(
                        "http",
                        self._single_facet(http, "http", child, source),
                    )
                )
            elif child.name == "websocket":
                fields.append(
                    ProjectedField(
                        "websocket",
                        self._single_facet(
                            websocket,
                            "websocket",
                            child,
                            source,
                        ),
                    )
                )
            elif child.name == "rpc":
                fields.append(ProjectedField("rpc", project_rpc(identity, source, child)))
            elif child.name == "schedule":
                fields.append(
                    ProjectedField(
                        "schedule",
                        self._single_facet(
                            schedule,
                            "schedule",
                            child,
                            source,
                        ),
                    )
                )
        return _object(fields)

    def _single_facet(
        self,
        values: list[HttpFacet] | list[WebSocketFacet] | list[ScheduleFacet],
        kind: str,
        request: RequestedField,
        owner: Operation,
    ) -> ProjectedValue:
        if not values:
            return ProjectedNull()
        if len(values) != 1:
            raise ContextProjectionError(
                "context.projection.runtime_gap",
                f"current Runtime IR has {len(values)} {kind} facets; Task 03 requires singular facet cardinality",
            )
        if kind == "http":
            if not isinstance(values[0], HttpFacet):
                raise RuntimeError("http facet type mismatch")
            return self._project_http(values[0], request, owner)
        if kind == "websocket":
            if not isinstance(values[0], WebSocketFacet):
                raise RuntimeError("websocket facet type mismatch")
            return self._project_websocket(values[0], request, owner)
        if not isinstance(values[0], ScheduleFacet):
            raise RuntimeError("schedule facet type mismatch")
        return self._project_schedule(values[0], request)

    def _project_http(
        self,
        source: HttpFacet,
        request: RequestedField,
        owner: Operation,
    ) -> ProjectedObject:
        fields: list[ProjectedField] = []
        for child in requested_children(request, ContextTypeRef("http-facet")):
            if (metadata := facet_metadata_field(source, child)) is not None:
                fields.append(metadata)
            elif child.name == "is":
                fields.append(
                    ProjectedField(
                        "is",
                        project_flags(
                            child,
                            "http-method-classification",
                            frozenset({source.method.lower()}),
                        ),
                    )
                )
            elif child.name == "method":
                fields.append(ProjectedField("method", ProjectedScalar(source.method)))
            elif child.name == "status":
                fields.append(
                    ProjectedField("status", ProjectedScalar(success_status(source, owner)))
                )
            elif child.name == "path":
                fields.append(
                    ProjectedField(
                        "path",
                        self._http_path(source.path, owner, child),
                    )
                )
            elif child.name == "inputs":
                items = [self._http_input(item, child) for item in source.inputs]
                fields.append(ProjectedField("inputs", ProjectedCollection(tuple(items))))
            elif child.name == "body_is_input":
                fields.append(
                    ProjectedField(
                        "body_is_input",
                        ProjectedScalar(body_is_input(self.session.ir, owner, source)),
                    )
                )
            elif child.name == "input_groups":
                groups: list[ProjectedField] = []
                for group in requested_children(child, ContextTypeRef("http-input-groups")):
                    kind = group.name.replace("_", "-")
                    group_items = tuple(
                        self._http_input(item, group)
                        for item in source.inputs
                        if item.source.kind == kind
                    )
                    groups.append(ProjectedField(group.name, ProjectedCollection(group_items)))
                fields.append(ProjectedField("input_groups", _object(groups)))
            elif child.name == "outputs":
                fields.append(ProjectedField("outputs", self._http_outputs(source, child)))
            elif child.name in {"auth", "clear"}:
                values = source.auth if child.name == "auth" else source.clear
                fields.append(
                    ProjectedField(
                        child.name,
                        ProjectedCollection(
                            tuple(project_credential(item, child) for item in values)
                        ),
                    )
                )
            elif child.name == "issue":
                issued = tuple(project_issue(item, child) for item in source.issue)
                fields.append(ProjectedField("issue", ProjectedCollection(issued)))
            elif child.name == "origin":
                fields.append(ProjectedField("origin", _optional(source.origin)))
            elif child.name == "query_style":
                style = source.query_style
                encodings = {
                    "arrays": (style and style.arrays) or "repeat",
                    "objects": (style and style.objects) or "flat",
                    "dates": (style and style.dates) or "iso",
                }
                fields.append(
                    ProjectedField(
                        "query_style",
                        _object(
                            [
                                ProjectedField(item.name, ProjectedScalar(encodings[item.name]))
                                for item in requested_children(child, ContextTypeRef("query-style"))
                            ]
                        ),
                    )
                )
            elif child.name == "failures":
                items = []
                for failure_binding in source.failures:
                    failure_fields: list[ProjectedField] = []
                    for requested in requested_children(
                        child, ContextTypeRef("http-failure-binding")
                    ):
                        if requested.name == "failure":
                            failure_fields.append(
                                ProjectedField(
                                    "failure",
                                    project_semantic_link(
                                        semantic_link_source(failure_binding.failure.ref),
                                        requested,
                                        self.names,
                                    ),
                                )
                            )
                        elif requested.name == "status":
                            failure_fields.append(
                                ProjectedField("status", ProjectedScalar(failure_binding.status))
                            )
                        elif requested.name == "representation":
                            failure_fields.append(
                                ProjectedField(
                                    "representation",
                                    ProjectedNull()
                                    if failure_binding.representation is None
                                    else self._representation(
                                        failure_binding.representation,
                                        requested,
                                    ),
                                )
                            )
                    items.append(_object(failure_fields))
                fields.append(ProjectedField("failures", ProjectedCollection(tuple(items))))
        return _object(fields)

    def _http_input(
        self, input_binding: HttpInputBinding, request: RequestedField
    ) -> ProjectedObject:
        source = input_binding.source
        fields: list[ProjectedField] = []
        for child in requested_children(request, ContextTypeRef("http-input-binding")):
            if child.name == "is":
                fields.append(
                    ProjectedField(
                        "is",
                        project_flags(
                            child,
                            "http-input-classification",
                            frozenset({source.kind.replace("-", "_")}),
                        ),
                    )
                )
            elif child.name == "port":
                fields.append(
                    ProjectedField(
                        "port", self.project_operation_port_link(input_binding.port, child)
                    )
                )
            elif child.name == "kind":
                fields.append(ProjectedField("kind", ProjectedScalar(source.kind)))
            elif child.name == "name":
                name = (
                    source.name
                    if isinstance(
                        source,
                        (
                            PathInput,
                            QueryInput,
                            HeaderInput,
                            CookieInput,
                            MultipartInput,
                            FormInput,
                        ),
                    )
                    else None
                )
                fields.append(ProjectedField("name", _optional(name)))
            elif child.name == "confirmed_by":
                confirmer = (
                    source.confirmed_by.ref
                    if isinstance(source, PathInput) and source.confirmed_by
                    else None
                )
                fields.append(
                    ProjectedField(
                        "confirmed_by",
                        _optional(
                            None if confirmer is None else confirmer.removeprefix("#/policies/")
                        ),
                    )
                )
            elif child.name == "representation":
                representation = source.representation if isinstance(source, BodyInput) else None
                fields.append(
                    ProjectedField(
                        "representation",
                        ProjectedNull()
                        if representation is None
                        else self._representation(representation, child),
                    )
                )
        return _object(fields)

    def _http_path(
        self,
        local: str,
        owner: Operation,
        request: RequestedField,
    ) -> ProjectedObject:
        fields: list[ProjectedField] = []
        for child in requested_children(request, ContextTypeRef("http-path")):
            if child.name == "local":
                fields.append(ProjectedField("local", ProjectedScalar(local)))
            elif child.name == "effective":
                fields.append(
                    ProjectedField(
                        "effective",
                        ProjectedScalar(self._effective_http_path(owner, local)),
                    )
                )
            elif child.name == "segments":
                fields.append(
                    ProjectedField(
                        "segments",
                        ProjectedCollection(
                            tuple(
                                self._http_path_segment(kind, value, child)
                                for kind, value in http_path_segments(local)
                            )
                        ),
                    )
                )
            else:
                self._unsupported("HttpPathContext", child.name)
        return _object(fields)

    def _effective_http_path(self, owner: Operation, local: str) -> str:
        application = (
            operation_application(self.session, owner) if self.session.ir.applications else None
        )
        application_root = (
            application.facets.http.root
            if application is not None
            and application.facets is not None
            and application.facets.http is not None
            else None
        )

        group_roots: list[str] = []
        current_ref: str | None = owner.group.ref
        visited: set[str] = set()
        while current_ref is not None:
            if current_ref in visited:
                raise ContextProjectionError(
                    "context.projection.group_cycle",
                    f"group ancestry contains a cycle at {current_ref!r}",
                )
            visited.add(current_ref)

            key = current_ref.removeprefix("#/groups/")
            group = self.session.ir.groups.get(key)
            if group is None:
                raise ContextProjectionError(
                    "context.projection.group_missing",
                    f"operation group {current_ref!r} is unavailable",
                )
            if group.facets is not None and group.facets.http is not None:
                group_roots.append(group.facets.http.root)
            current_ref = group.parent.ref if group.parent is not None else None

        group_roots.reverse()
        return join_http_paths(application_root, *group_roots, local)

    def _http_path_segment(self, kind: str, value: str, request: RequestedField) -> ProjectedObject:
        fields: list[ProjectedField] = []
        for child in requested_children(request, ContextTypeRef("http-path-segment")):
            if child.name == "is":
                fields.append(
                    ProjectedField(
                        "is",
                        project_flags(child, "http-path-segment-classification", frozenset({kind})),
                    )
                )
            elif child.name == "kind":
                fields.append(ProjectedField("kind", ProjectedScalar(kind)))
            elif child.name == "literal":
                fields.append(
                    ProjectedField(
                        "literal", ProjectedScalar(value) if kind == "literal" else ProjectedNull()
                    )
                )
            elif child.name == "parameter":
                fields.append(
                    ProjectedField(
                        "parameter",
                        self.names.project(value, child)
                        if kind == "parameter"
                        else ProjectedNull(),
                    )
                )
        return _object(fields)

    def _project_websocket(
        self,
        source: WebSocketFacet,
        request: RequestedField,
        owner: Operation,
    ) -> ProjectedObject:
        fields: list[ProjectedField] = []
        for child in requested_children(request, ContextTypeRef("web-socket-facet")):
            if (metadata := facet_metadata_field(source, child)) is not None:
                fields.append(metadata)
            elif child.name == "path":
                fields.append(ProjectedField("path", self._http_path(source.path, owner, child)))
            elif child.name == "recheck":
                fields.append(
                    ProjectedField(
                        "recheck",
                        ProjectedNull()
                        if source.recheck is None
                        else _object(
                            [
                                ProjectedField("seconds", ProjectedScalar(source.recheck.seconds))
                                for item in requested_children(child, ContextTypeRef("seconds"))
                                if item.name == "seconds"
                            ]
                        ),
                    )
                )
        return _object(fields)

    def _project_schedule(
        self,
        source: ScheduleFacet,
        request: RequestedField,
    ) -> ProjectedObject:
        fields: list[ProjectedField] = []
        for child in requested_children(request, ContextTypeRef("schedule-facet")):
            if (metadata := facet_metadata_field(source, child)) is not None:
                fields.append(metadata)
                continue
            if child.name == "identity":
                fields.append(ProjectedField("identity", ProjectedScalar("system")))
                continue
            if child.name in {"authority", "overlap", "missed", "batch"}:
                value = getattr(source, child.name)
                fields.append(
                    ProjectedField(
                        child.name, ProjectedNull() if value is None else ProjectedScalar(value)
                    )
                )
                continue
            if child.name != "schedule":
                continue
            schedule_fields: list[ProjectedField] = []
            schedule = source.schedule
            context_type = (
                ContextTypeRef("interval-schedule")
                if isinstance(schedule, IntervalSchedule)
                else ContextTypeRef("daily-schedule")
            )
            for requested in requested_children(child, context_type):
                if requested.name == "kind":
                    schedule_fields.append(ProjectedField("kind", ProjectedScalar(schedule.kind)))
                elif requested.name == "every" and isinstance(schedule, IntervalSchedule):
                    schedule_fields.append(
                        ProjectedField("every", self._seconds(schedule.every.seconds, requested))
                    )
                elif requested.name == "hour" and isinstance(schedule, DailySchedule):
                    schedule_fields.append(ProjectedField("hour", ProjectedScalar(schedule.hour)))
                elif requested.name == "minute" and isinstance(schedule, DailySchedule):
                    schedule_fields.append(
                        ProjectedField("minute", ProjectedScalar(schedule.minute))
                    )
                elif requested.name == "time_zone" and isinstance(schedule, DailySchedule):
                    schedule_fields.append(
                        ProjectedField("time_zone", ProjectedScalar(schedule.time_zone))
                    )
                elif requested.name in {"skipped", "repeated"} and isinstance(
                    schedule, DailySchedule
                ):
                    value = getattr(schedule, requested.name)
                    schedule_fields.append(
                        ProjectedField(
                            requested.name,
                            ProjectedNull() if value is None else ProjectedScalar(value),
                        )
                    )
            fields.append(ProjectedField("schedule", _object(schedule_fields)))
        return _object(fields)
