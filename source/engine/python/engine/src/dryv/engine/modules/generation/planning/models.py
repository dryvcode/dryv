from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace
from typing import Literal, TypeAlias

from dryv.engine.contracts.engine import (
    Diagnostic,
    PlannedArtifact,
    PlannedArtifactTrace,
    PlannedExportMember,
    PlannedGeneratedDependency,
    PlannedPartition,
    PlannedSubject,
)
from dryv.engine.contracts.engine import (
    PlannedSymbol as PublicPlannedSymbol,
)
from dryv.engine.contracts.generation.packs import BarrelMode, SelectionScope, SelectionSubject
from dryv.engine.contracts.generation.packs.templates import ArtifactOwnership
from dryv.engine.modules.generation.memo import ObjectMemo
from dryv.engine.modules.generation.packs import DiscoveredPackFile

PartitionAxisKind: TypeAlias = Literal["subject", "all", "feature", "group", "global"]
InvocationKind: TypeAlias = Literal["selection", "global", "export"]
FileMode: TypeAlias = Literal["raw", "rendered"]
ResolvedInputScalar: TypeAlias = str | int | float | bool
ResolvedInputValue: TypeAlias = (
    ResolvedInputScalar | tuple[str, ...] | tuple[int | float, ...] | tuple[bool, ...]
)


@dataclass(frozen=True, slots=True)
class ResolvedPackInput:
    name: str
    value: ResolvedInputValue


@dataclass(frozen=True, slots=True)
class PlannedPack:
    activation: str
    key: str
    pack_root: str
    source_root: str
    destination_root: str
    destination_name: str
    inputs: tuple[ResolvedPackInput, ...]


@dataclass(frozen=True, slots=True)
class SubjectIdentity:
    subject: SelectionSubject
    ref: str
    part: str | None = None

    def __post_init__(self) -> None:
        if not self.ref:
            raise ValueError("subject identity ref must not be empty")
        if self.subject == "view.part":
            if not self.part:
                raise ValueError("view.part identity requires a part name")
        elif self.part is not None:
            raise ValueError("only view.part identities may carry a part name")

    @property
    def stable_id(self) -> str:
        if self.part is None:
            return self.ref
        return f"{self.ref}::part:{self.part}"

    @property
    def local_name(self) -> str:
        if self.part is not None:
            return self.part
        return self.ref.rsplit("/", 1)[-1]

    @property
    def sort_key(self) -> tuple[str, str, str]:
        return (self.subject, self.ref, self.part or "")

    def to_public(self) -> PlannedSubject:
        return PlannedSubject(subject=self.subject, ref=self.ref, part=self.part)


@dataclass(frozen=True, slots=True)
class PartitionAxis:
    kind: PartitionAxisKind
    subject: SelectionSubject | None = None

    def __post_init__(self) -> None:
        if self.kind == "subject" and self.subject is None:
            raise ValueError("subject partition axes require a subject kind")
        if self.kind != "subject" and self.subject is not None:
            raise ValueError("only subject partition axes carry a subject kind")

    @property
    def stable_id(self) -> str:
        if self.subject is None:
            return self.kind
        return f"subject:{self.subject}"


@dataclass(frozen=True, slots=True)
class SelectionPartition:
    selection_key: str
    subject: SelectionSubject
    scope: SelectionScope
    axis: PartitionAxis
    key: str
    represented_subjects: tuple[SubjectIdentity, ...]

    @property
    def stable_id(self) -> str:
        return f"selection:{self.selection_key}:{self.axis.stable_id}:{self.key}"

    def to_public(self) -> PlannedPartition:
        return PlannedPartition(axis=self.axis.kind, key=self.key, subject=self.axis.subject)


@dataclass(frozen=True, slots=True)
class ExportPartition:
    template_key: str
    axis: PartitionAxis
    key: str
    represented_subjects: tuple[SubjectIdentity, ...]

    @property
    def stable_id(self) -> str:
        return f"export:{self.template_key}:{self.axis.stable_id}:{self.key}"

    def to_public(self) -> PlannedPartition:
        return PlannedPartition(axis=self.axis.kind, key=self.key, subject=self.axis.subject)


InvocationPartition: TypeAlias = SelectionPartition | ExportPartition


@dataclass(frozen=True, slots=True)
class PlannedSymbol:
    key: str | None
    value: str

    def __post_init__(self) -> None:
        if not self.value:
            raise ValueError("planned symbol value must not be empty")

    @property
    def stable_id(self) -> str:
        return f"{self.key or 'primary'}:{self.value}"

    def to_public(self) -> PublicPlannedSymbol:
        return PublicPlannedSymbol(key=self.key, value=self.value)


@dataclass(frozen=True, slots=True)
class ResolvedTemplateOutput:
    name: str | None = None
    path: tuple[str, ...] = ()
    symbols: tuple[PlannedSymbol, ...] = ()
    members: tuple[tuple[SubjectIdentity, PlannedSymbol], ...] = ()
    """Individual declarations co-located by a group or feature selection."""
    destination: str | None = None
    """The named output slot, or None for the activation's default destination."""


@dataclass(frozen=True, slots=True)
class DestinationRoots:
    """Where one activation writes: its default destination and each named output slot."""

    default_name: str
    default_root: str
    slots: Mapping[str, tuple[str, str]]
    """Output slot -> (code destination name, resolved root)."""

    def resolve(self, slot: str | None) -> tuple[str, str]:
        if slot is None:
            return self.default_name, self.default_root
        return self.slots[slot]


@dataclass(frozen=True, slots=True)
class InvocationIdentity:
    pack: str
    template: str
    kind: InvocationKind
    partition: str

    @property
    def stable_id(self) -> str:
        return f"{self.pack}:{self.template}:{self.kind}:{self.partition}"


@dataclass(frozen=True, slots=True)
class InvocationProvenance:
    selection_key: str | None
    scope: SelectionScope | None
    partition_axis: str | None
    partition_key: str | None


@dataclass(frozen=True, slots=True)
class TemplateInvocationPlan:
    identity: InvocationIdentity
    pack: str
    pack_key: str
    template_key: str
    kind: InvocationKind
    partition: InvocationPartition | None
    represented_subjects: tuple[SubjectIdentity, ...]
    output: ResolvedTemplateOutput
    source_boundary: str
    imports: tuple[str, ...] = ()
    member_imports: tuple[str, ...] = ()
    """Same-pack templates whose artifacts representing this invocation's subjects it imports."""
    need_imports: tuple[str, ...] = ()
    transitive_imports: frozenset[str] = frozenset()
    """Imports (template keys, or ``need:<slot>``) that follow references transitively."""
    """Slots this invocation imports through the pack's `needs` (decision 0014)."""
    exports: tuple[str, ...] = ()
    barrel: BarrelMode | None = None
    provenance: InvocationProvenance | None = None


@dataclass(frozen=True, slots=True)
class FileIdentity:
    pack: str
    owner: str
    invocation: str
    source: str

    @property
    def stable_id(self) -> str:
        return f"{self.pack}:{self.owner}:{self.invocation}:{self.source}"


@dataclass(frozen=True, slots=True)
class FileProvenance:
    source_path: str
    static_prefix: tuple[str, ...]
    output_path: tuple[str, ...]
    static_suffix: tuple[str, ...]
    output_name: str | None
    renderer_extension: str | None


@dataclass(frozen=True, slots=True)
class InvocationOwnershipEdge:
    invocation: InvocationIdentity
    artifact: FileIdentity


@dataclass(frozen=True, slots=True)
class GeneratedDependency:
    consumer: RepresentationKey
    producer: RepresentationKey
    producer_file: FileIdentity
    producer_path: str
    producer_symbols: tuple[PlannedSymbol, ...]
    slot: str | None = None
    """The bound slot for a cross-pack dependency; None within one pack."""

    @property
    def sort_key(self) -> tuple[str, str, tuple[str, str, str], tuple[str, str, str], str]:
        return (
            self.producer.template,
            self.producer_path,
            self.consumer.subject.sort_key,
            self.producer.subject.sort_key,
            self.producer_file.stable_id,
        )


@dataclass(frozen=True, slots=True)
class ExportEdge:
    barrel: FileIdentity
    producer: FileIdentity
    producer_template: str | None
    producer_path: str
    producer_symbols: tuple[PlannedSymbol, ...]
    order: int

    @property
    def sort_key(self) -> tuple[int, str, str]:
        return (self.order, self.producer_path, self.producer.stable_id)


@dataclass(frozen=True, slots=True)
class PlannedFileArtifact:
    identity: FileIdentity
    pack: str
    pack_key: str
    template_key: str | None
    invocation: InvocationIdentity | None
    partition: InvocationPartition | None
    source_resource: DiscoveredPackFile
    source_path: str
    pack_path: str
    workspace_path: str
    mode: FileMode
    renderer: str | None
    represented_subjects: tuple[SubjectIdentity, ...]
    symbols: tuple[PlannedSymbol, ...]
    generated_dependencies: tuple[GeneratedDependency, ...]
    exports: tuple[ExportEdge, ...]
    provenance: FileProvenance
    selection_key: str | None = None
    ownership: ArtifactOwnership = "managed"
    """managed: Dryv owns the file. scaffold: created only when missing, then owned by the project."""
    destination_name: str = ""
    """The code destination this file is written to (the activation's default or an output slot's)."""

    @property
    def sort_key(self) -> tuple[str, str, str]:
        return (self.workspace_path, self.pack, self.identity.stable_id)

    def with_dependencies(
        self,
        dependencies: tuple[GeneratedDependency, ...],
    ) -> PlannedFileArtifact:
        return replace(self, generated_dependencies=dependencies)

    def with_exports(self, exports: tuple[ExportEdge, ...]) -> PlannedFileArtifact:
        return replace(self, exports=exports)

    def to_public(self) -> PlannedArtifact:
        """The wire form of this artifact. It is built from frozen data, so it is built once per artifact."""
        return _public_artifact(self)

    def _build_public(self) -> PlannedArtifact:
        partition = self.partition.to_public() if self.partition is not None else None
        dependencies = [
            PlannedGeneratedDependency(
                template=item.producer.template,
                consumer=item.consumer.subject.to_public(),
                subject=item.producer.subject.to_public(),
                path=item.producer_path,
                symbols=[symbol.to_public() for symbol in item.producer_symbols],
                pack=None if item.slot is None else item.producer.pack,
                slot=item.slot,
            )
            for item in self.generated_dependencies
        ]
        exports = [
            PlannedExportMember(
                template=item.producer_template,
                path=item.producer_path,
                symbols=[symbol.to_public() for symbol in item.producer_symbols],
            )
            for item in self.exports
        ]
        trace = PlannedArtifactTrace.model_validate(
            {
                "packActivation": self.pack,
                "packKey": self.pack_key,
                "template": self.template_key,
                "selection": self.selection_key,
                "source": self.source_path,
                "outputName": self.provenance.output_name,
                "outputPath": list(self.provenance.output_path),
                "rendererExtension": self.provenance.renderer_extension,
            }
        )
        return PlannedArtifact.model_validate(
            {
                "id": self.identity.stable_id,
                "pack": self.pack,
                "packKey": self.pack_key,
                "template": self.template_key,
                "source": self.source_path,
                "path": self.workspace_path,
                "mode": self.mode,
                "ownership": self.ownership,
                "renderer": self.renderer,
                "partition": partition,
                "subjects": [item.to_public() for item in self.represented_subjects],
                "symbols": [item.to_public() for item in self.symbols],
                "dependencies": dependencies,
                "exports": exports,
                "trace": trace,
            }
        )


@dataclass(frozen=True, slots=True)
class RepresentationKey:
    pack: str
    template: str
    subject: SubjectIdentity

    @property
    def stable_id(self) -> str:
        return f"{self.pack}:{self.template}:{self.subject.stable_id}"


@dataclass(frozen=True, slots=True)
class PlannedRepresentation:
    key: RepresentationKey
    invocation: InvocationIdentity
    files: tuple[FileIdentity, ...]
    symbols: tuple[PlannedSymbol, ...]


@dataclass(frozen=True, slots=True)
class RepresentationIndex:
    entries: tuple[PlannedRepresentation, ...]

    def find(
        self,
        pack: str,
        template: str,
        subject: SubjectIdentity,
    ) -> PlannedRepresentation | None:
        return _representation_lookup(self).get((pack, template, subject))


_representation_lookups: dict[
    int,
    tuple[
        RepresentationIndex,
        dict[tuple[str, str, SubjectIdentity], PlannedRepresentation],
    ],
] = {}
_MAX_REPRESENTATION_LOOKUPS = 32


def _representation_lookup(
    index: RepresentationIndex,
) -> dict[tuple[str, str, SubjectIdentity], PlannedRepresentation]:
    """Key index of one RepresentationIndex, built on first use (the first entry for a key wins).

    Dependency resolution asks `find` once per consumer and producer, so scanning `entries` each time made it
    quadratic. The index object is frozen, so the lookup is kept by its identity (and the object is held so
    the identity cannot be reused).
    """
    cached = _representation_lookups.get(id(index))
    if cached is not None and cached[0] is index:
        return cached[1]
    lookup: dict[tuple[str, str, SubjectIdentity], PlannedRepresentation] = {}
    for entry in index.entries:
        lookup.setdefault((entry.key.pack, entry.key.template, entry.key.subject), entry)
    if len(_representation_lookups) >= _MAX_REPRESENTATION_LOOKUPS:
        _representation_lookups.clear()
    _representation_lookups[id(index)] = (index, lookup)
    return lookup


def _build_public_artifact(artifact: PlannedFileArtifact) -> PlannedArtifact:
    return artifact._build_public()


_public_artifact = ObjectMemo(_build_public_artifact, limit=16384)


@dataclass(frozen=True, slots=True)
class GenerationPlan:
    packs: tuple[PlannedPack, ...] = ()
    invocations: tuple[TemplateInvocationPlan, ...] = ()
    artifacts: tuple[PlannedFileArtifact, ...] = ()
    ownership_edges: tuple[InvocationOwnershipEdge, ...] = ()
    generated_dependencies: tuple[GeneratedDependency, ...] = ()
    export_edges: tuple[ExportEdge, ...] = ()
    representations: RepresentationIndex = RepresentationIndex(())
    diagnostics: tuple[Diagnostic, ...] = ()

    @property
    def success(self) -> bool:
        return not any(item.severity == "error" for item in self.diagnostics)

    def public_artifacts(self) -> list[PlannedArtifact]:
        ordered = sorted(self.artifacts, key=lambda value: value.sort_key)
        return [item.to_public() for item in ordered]


class PlanningError(RuntimeError):
    def __init__(self, code: str, message: str, *, source: str = "planner") -> None:
        super().__init__(message)
        self.code = code
        self.source = source


def diagnostic_from_error(error: PlanningError) -> Diagnostic:
    return Diagnostic(
        severity="error",
        code=error.code,
        message=str(error),
        source=error.source,
    )


def warning(code: str, message: str, *, source: str = "planner") -> Diagnostic:
    return Diagnostic(severity="warning", code=code, message=message, source=source)


@dataclass(frozen=True, slots=True)
class BoundProvider:
    """The planned provider pack templates that fill one slot for a consumer."""

    pack: str
    templates: tuple[str, ...]
    representations: RepresentationIndex
    artifacts: Mapping[FileIdentity, PlannedFileArtifact]
