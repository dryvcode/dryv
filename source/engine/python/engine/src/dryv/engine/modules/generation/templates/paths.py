from __future__ import annotations

import re
from dataclasses import dataclass
from dataclasses import field as dataclass_field
from functools import lru_cache

from dryv.engine.contracts.generation.packs import (
    PackInputDeclaration,
    SelectionScope,
    SelectionSubject,
)
from dryv.engine.contracts.generation.templates import ContextRequirementSet
from dryv.engine.modules.generation.context.models import (
    ContextFieldDefinition,
    ContextTypeRef,
    MetadataRootDefinition,
)
from dryv.engine.modules.generation.context.registry import (
    CONTEXT_TYPE_BY_KEY,
    METADATA_ROOTS,
    SUBJECT_CONTEXTS,
)


class ContextRequestError(ValueError):
    def __init__(self, code: str, path: str, message: str) -> None:
        self.code = code
        self.path = path
        super().__init__(f"{path}: {message}")


@dataclass(frozen=True, slots=True)
class PathSegment:
    name: str
    collection: bool = False


@dataclass(frozen=True, slots=True)
class ContextPath:
    segments: tuple[PathSegment, ...]

    @property
    def canonical(self) -> str:
        return ".".join(s.name + ("[]" if s.collection else "") for s in self.segments)


@lru_cache(maxsize=8192)
def parse_path(path: str) -> ContextPath:
    segments: list[PathSegment] = []
    for part in path.split("."):
        match = re.fullmatch(r"([A-Za-z_][A-Za-z0-9_-]*)(\[\])?", part)
        if match is None:
            raise ContextRequestError("context.request.invalid", path, "invalid canonical path")
        segments.append(PathSegment(match[1], match[2] is not None))
    return ContextPath(tuple(segments))


@dataclass(frozen=True, slots=True)
class DeclaredInput:
    name: str
    # Envelopes key path validation caches; list defaults and allowed values are unhashable.
    declaration: PackInputDeclaration = dataclass_field(hash=False)


@dataclass(frozen=True, slots=True)
class InvocationEnvelope:
    subject: SelectionSubject | None = None
    scope: SelectionScope | None = None
    inputs: tuple[DeclaredInput, ...] = ()
    symbol_keys: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class ValidatedPath:
    path: ContextPath
    root: ContextPath
    root_type: ContextTypeRef
    targets: tuple[ContextTypeRef, ...]
    subtree: bool = False


@dataclass(frozen=True, slots=True)
class ValidatedRequirements:
    paths: tuple[ValidatedPath, ...]


def _fields(target: ContextTypeRef) -> tuple[ContextFieldDefinition, ...]:
    definition = CONTEXT_TYPE_BY_KEY[target.key]
    if definition.variants:
        return tuple(field for variant in definition.variants for field in _fields(variant))
    return definition.fields


def metadata_root_available(metadata: MetadataRootDefinition, scope: str | None) -> bool:
    availability = metadata.availability
    available = any(
        a in availability for a in ("all-invocations", "rendered-file", "global-demand")
    )
    available |= scope == "collects.scope" and "collects-scope" in availability
    available |= scope == "collects.group" and "collects-group" in availability
    available |= scope == "collects.feature" and "collects-feature" in availability
    return available


def _root(path: ContextPath, envelope: InvocationEnvelope) -> tuple[ContextPath, ContextTypeRef]:
    names = tuple(s.name for s in path.segments)
    candidates: list[tuple[tuple[str, ...], ContextTypeRef, bool, bool]] = []
    for metadata in METADATA_ROOTS:
        available = metadata_root_available(metadata, envelope.scope)
        candidates.append((metadata.root.segments, metadata.context_type, False, available))
    for subject in SUBJECT_CONTEXTS:
        selected = subject.subject == envelope.subject and envelope.scope in subject.allowed_scopes
        candidates.append(
            (
                subject.singular_root.segments,
                subject.context_type,
                False,
                selected and envelope.scope == "each",
            )
        )
        candidates.append(
            (
                subject.plural_root.segments,
                subject.context_type,
                True,
                selected and envelope.scope != "each",
            )
        )
    unavailable = False
    for root, target, collection, available in sorted(candidates, key=lambda c: -len(c[0])):
        if names[: len(root)] != root:
            continue
        if not available:
            # A compound subject root (views.parts) may overlap a field on an
            # available parent root (views[].parts). Try that parent first.
            unavailable = True
            continue
        expected = tuple(
            PathSegment(n, collection and i == len(root) - 1) for i, n in enumerate(root)
        )
        actual = path.segments[: len(root)]
        # Collection containers may be tested for presence without traversing items.
        if actual != expected and not (
            len(actual) == len(path.segments) and actual == tuple(PathSegment(n) for n in root)
        ):
            raise ContextRequestError(
                "context.request.invalid", path.canonical, "invalid root collection traversal"
            )
        return ContextPath(actual), target
    if unavailable:
        raise ContextRequestError(
            "context.root.unavailable", path.canonical, "root is unavailable for this invocation"
        )
    raise ContextRequestError("context.request.invalid", path.canonical, "unknown context root")


@lru_cache(maxsize=65536)
def _validate_path_cached(
    path: ContextPath, envelope: InvocationEnvelope, subtree: bool
) -> ValidatedPath:
    return _validate_path(path, envelope, subtree=subtree)


def validate_path(
    path: ContextPath, envelope: InvocationEnvelope, *, subtree: bool = False
) -> ValidatedPath:
    """Pure in its arguments; artifacts of one template share paths and envelopes, so equal calls share one result."""
    return _validate_path_cached(path, envelope, subtree)


def _validate_path(
    path: ContextPath, envelope: InvocationEnvelope, *, subtree: bool = False
) -> ValidatedPath:
    root, root_type = _root(path, envelope)
    targets: tuple[ContextTypeRef, ...] = (root_type,)
    for index, segment in enumerate(path.segments[len(root.segments) :], start=len(root.segments)):
        last = index == len(path.segments) - 1
        next_targets: list[ContextTypeRef] = []
        matched = False
        for target in targets:
            definition = CONTEXT_TYPE_BY_KEY[target.key]
            if definition.kind == "named-map":
                if definition.named_map_key_policy == "pack-input-declaration":
                    declaration = next(
                        (i.declaration for i in envelope.inputs if i.name == segment.name), None
                    )
                    if declaration is None:
                        continue
                    collection = declaration.type.endswith("[]")
                else:
                    if segment.name not in envelope.symbol_keys:
                        continue
                    collection = False
                if last and (not segment.collection or collection):
                    matched = True
                continue
            for field in _fields(target):
                if field.name != segment.name:
                    continue
                collection = field.cardinality == "collection"
                if segment.collection != collection and not (
                    last and collection and not segment.collection
                ):
                    continue
                matched = True
                next_targets.extend(field.targets)
        if not matched:
            raise ContextRequestError(
                "context.request.invalid",
                path.canonical,
                "unknown field, undeclared map key, scalar traversal, or invalid []",
            )
        targets = tuple(dict.fromkeys(next_targets))
    if targets and any(CONTEXT_TYPE_BY_KEY[t.key].kind == "named-map" for t in targets):
        raise ContextRequestError(
            "context.request.invalid",
            path.canonical,
            "named maps require one explicit declared key",
        )
    # A scalar has no children: a subtree request for it is an exact request.
    subtree = subtree and bool(targets)
    return ValidatedPath(path, root, root_type, targets, subtree)


_validated: dict[
    tuple[object, ...],
    tuple[ValidatedRequirements, ContextRequirementSet, tuple[DeclaredInput, ...]],
] = {}
_VALIDATED_LIMIT = 4096


def validate_requirements(
    requirements: ContextRequirementSet, envelope: InvocationEnvelope
) -> ValidatedRequirements:
    """Validate a template's context requirements against an invocation.

    Every artifact of a template asks with the same analysis result and an envelope that differs only in its
    symbol keys, so the answer is kept per (requirements object, envelope). The key holds the requirements and
    the declared inputs by identity (both are shared, frozen objects) and the entry holds them so the ids stay
    valid; the result is frozen too.
    """
    key = (
        id(requirements),
        envelope.subject,
        envelope.scope,
        id(envelope.inputs),
        envelope.symbol_keys,
    )
    cached = _validated.get(key)
    if cached is not None and cached[1] is requirements and cached[2] is envelope.inputs:
        return cached[0]
    result = _validate_requirements(requirements, envelope)
    if len(_validated) >= _VALIDATED_LIMIT:
        _validated.clear()
    _validated[key] = (result, requirements, envelope.inputs)
    return result


def _validate_requirements(
    requirements: ContextRequirementSet, envelope: InvocationEnvelope
) -> ValidatedRequirements:
    return ValidatedRequirements(
        tuple(
            [validate_path(parse_path(r.path), envelope) for r in requirements.exact]
            + [
                validate_path(parse_path(r.path), envelope, subtree=True)
                for r in requirements.subtree
            ]
        )
    )
