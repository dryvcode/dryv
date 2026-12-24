from __future__ import annotations

from collections.abc import Sequence
from typing import Literal, Self, TypeAlias

from pydantic import Field, field_validator, model_validator

from dryv.engine.contracts.generation.actions import ActionSet, ChoiceGroup
from dryv.engine.contracts.semantic.common import ContractModel

from .backends import BackendCapabilities
from .common import (
    ContextKey,
    PackInfo,
    PackInputDeclaration,
    PackKey,
    PackPlugin,
    PackSourceRoot,
    RegistryKey,
)
from .selection import Selection
from .slots import SLOT_SUBJECTS, SlotName, SlotNeed, SlotProvision
from .templates import (
    ExportTemplateDefinition,
    NeedReference,
    SelectionTemplateDefinition,
    TemplateDefinition,
    TemplateReference,
)


class PackInputRef(ContractModel):
    ref: str = Field(
        validation_alias="$ref", serialization_alias="$ref", pattern=r"^#/inputs/[a-z][a-z0-9_]*$"
    )


class PackPackage(ContractModel):
    name: PackInputRef
    import_root: str | None = None


class PackDependencies(ContractModel):
    runtime: dict[str, str] = Field(default_factory=dict)
    dev: dict[str, str] = Field(default_factory=dict)


SecurityRule: TypeAlias = Literal[
    "authentication",
    "policies",
    "policy-decisions",
    "policy-groups",
    "policy-inclusion",
    "record-scope",
    "record-scope-alternatives",
    "record-scope-relation",
    "rate-limit",
    "rate-limit-keys",
    "unknown-properties",
    "query-absent-empty",
    "full-text",
    "unique-rules",
    "soft-delete",
    "replay-protection",
    "approval",
    "background-jobs",
    "schedules",
    "relay",
    "response-exclusion",
    "response-variants",
    "credentials",
    "streams",
    "event-delivery",
    "handwritten-events",
    "live-delivery",
    "audit",
    "cache-isolation",
    "batch-mutations",
    "read-paging",
    "read-bound",
    "list-filters",
    "dynamic-reads",
    "query-conditions",
    "query-aggregates",
    "query-grouping",
    "operation-paging",
    "owner-assignment",
]
"""Security meanings an Operation can declare and a pack can say it enforces."""


class PackCapabilities(ContractModel):
    rpc_executor: PackInputRef | None = None
    strict_schema_get: bool = False
    extension_inputs: list[Literal["empty", "fields"]] = Field(default_factory=list)
    shared_http_types: PackInputRef | None = None
    http_types: PackInputRef | None = None
    execution: PackInputRef | None = None
    extensions: list[Literal["provider", "query", "rank", "service"]] = Field(default_factory=list)
    backend: BackendCapabilities | None = None
    persistence: bool = False
    stores: bool = False
    references: bool = False
    partitioning: bool = False
    transaction_queries: bool = False
    transaction_data_steps: bool = False
    security: list[SecurityRule] = Field(default_factory=list)


class MigrationPackDefinition(ContractModel):
    dialect: Literal["postgresql"] = "postgresql"
    renderer: str = "jinja"
    up: str = Field(min_length=1)
    supports: list[str] = Field(min_length=1)

    @field_validator("up")
    @classmethod
    def portable_template(cls, value: str) -> str:
        if (
            value.startswith("/")
            or "\\" in value
            or any(part in {"", ".", ".."} for part in value.split("/"))
        ):
            raise ValueError("migration template path must be portable and relative")
        return value


class DryvPack(ContractModel):
    """Canonical Dryv template-pack document."""

    version: Literal["dryv.pack/v1alpha1"]
    key: PackKey
    source: PackSourceRoot
    info: PackInfo
    plugins: list[PackPlugin] = Field(default_factory=list)
    migrations: MigrationPackDefinition | None = None
    capabilities: PackCapabilities = Field(default_factory=PackCapabilities)
    layout: Literal["inject", "unit"] = "inject"
    package: PackPackage | None = None
    selections: dict[RegistryKey, Selection] = Field(default_factory=dict)
    templates: dict[RegistryKey, TemplateDefinition] = Field(default_factory=dict)
    inputs: dict[ContextKey, PackInputDeclaration] = Field(default_factory=dict)
    provides: dict[SlotName, list[SlotProvision]] = Field(default_factory=dict)
    needs: dict[SlotName, SlotNeed] = Field(default_factory=dict)
    dependencies: PackDependencies = Field(default_factory=PackDependencies)
    choose: dict[str, ChoiceGroup] = Field(default_factory=dict)
    actions: ActionSet = Field(default_factory=ActionSet)

    @field_validator("provides", mode="before")
    @classmethod
    def normalize_provides(cls, value: object) -> object:
        """A slot is provided by one ``$ref`` or, for multi-subject slots, a list of them."""
        if not isinstance(value, dict):
            return value
        return {
            slot: [provision] if isinstance(provision, dict) else provision
            for slot, provision in value.items()
        }

    @field_validator("needs", mode="before")
    @classmethod
    def normalize_needs(cls, value: object) -> object:
        if value is None:
            return {}
        if not isinstance(value, dict):
            return value
        return {
            slot: (
                {"strength": "required" if strength.get("required", True) else "optional"}
                if isinstance(strength, dict) and set(strength) == {"required"}
                else {"strength": strength}
                if isinstance(strength, str)
                else strength
            )
            for slot, strength in value.items()
        }

    @model_validator(mode="after")
    def validate_registry_references(self) -> Self:
        if self.info.replacement == self.key:
            raise ValueError("a deprecated pack cannot replace itself")
        for definitions in (self.actions.files, self.actions.final):
            for action in definitions.values():
                if any(isinstance(command, str) for command in action.commands):
                    raise ValueError(
                        "pack actions require inline commands; command IDs are project-scoped"
                    )
        if (
            self.package is not None
            and self.package.name.ref.removeprefix("#/inputs/") not in self.inputs
        ):
            raise ValueError("package.name must reference a declared pack input")
        requirement_names = [requirement.name for requirement in self.plugins]
        if len(requirement_names) != len(set(requirement_names)):
            raise ValueError("pack requirements must use unique provider names")

        claimed_extensions: dict[str, str] = {}
        for requirement in self.plugins:
            for extension in requirement.extensions or []:
                previous = claimed_extensions.get(extension)
                if previous is not None:
                    raise ValueError(
                        f"renderer extension {extension!r} is claimed by both "
                        f"{previous!r} and {requirement.name!r}"
                    )
                claimed_extensions[extension] = requirement.name

        for flag, input_ref, expected in (
            ("rpc_executor", self.capabilities.rpc_executor, "string"),
            ("shared_http_types", self.capabilities.shared_http_types, "string"),
            ("http_types", self.capabilities.http_types, "boolean"),
        ):
            if input_ref is None:
                continue
            setting = self.inputs.get(input_ref.ref.removeprefix("#/inputs/"))
            if setting is None or setting.type != expected or setting.selected is not None:
                raise ValueError(f"{flag} requires a declared {expected} configuration input")
        execution = self.capabilities.execution
        if execution is not None:
            control = self.inputs.get(execution.ref.removeprefix("#/inputs/"))
            if control is None or control.type != "boolean" or control.selected is not None:
                raise ValueError("execution requires a declared boolean configuration input")
        for key, declaration in self.inputs.items():
            if declaration.selected is not None and declaration.selected not in self.selections:
                raise ValueError(
                    f"input {key!r} references missing selection {declaration.selected!r}"
                )
        for template_key, template in self.templates.items():
            if template.when is not None:
                gate = self.inputs.get(template.when)
                if gate is None or gate.type != "boolean":
                    raise ValueError(
                        f"template {template_key!r} requires a declared boolean input for when"
                    )
            references: Sequence[TemplateReference | NeedReference]
            if isinstance(template, SelectionTemplateDefinition):
                if template.selection.key not in self.selections:
                    raise ValueError(
                        f"template {template_key!r} references missing selection "
                        f"{template.selection.key!r}"
                    )
                references = template.imports or []
            elif isinstance(template, ExportTemplateDefinition):
                references = template.exports
            else:
                references = []
            for reference in references:
                if isinstance(reference, NeedReference):
                    if reference.ref.slot not in self.needs:
                        raise ValueError(
                            f"template {template_key!r} imports {reference.ref.root!r}, "
                            "but the pack doesn't declare that need"
                        )
                    continue
                if reference.ref.key not in self.templates:
                    raise ValueError(
                        f"template {template_key!r} references missing template "
                        f"{reference.ref.key!r}"
                    )
        self._validate_slots()
        return self

    def _validate_slots(self) -> None:
        for slot, provisions in self.provides.items():
            covered = SLOT_SUBJECTS[slot]
            if not provisions:
                raise ValueError(f"slot {slot!r} must name at least one providing template")
            if len(covered) == 1 and len(provisions) > 1:
                raise ValueError(f"slot {slot!r} covers one subject, so it takes one template")
            provided_subjects: set[str] = set()
            for provision in provisions:
                template = self.templates.get(provision.template.key)
                if template is None:
                    raise ValueError(
                        f"slot {slot!r} is provided by missing template {provision.template.key!r}"
                    )
                if not isinstance(template, SelectionTemplateDefinition):
                    raise ValueError(f"slot {slot!r} must be provided by a selection template")
                subject = self.selections[template.selection.key].subject
                if subject not in covered:
                    raise ValueError(
                        f"pack.provides.subject_mismatch: slot {slot!r} covers "
                        f"{', '.join(covered)} subjects, but template "
                        f"{provision.template.key!r} selects {subject!r}"
                    )
                if subject in provided_subjects:
                    raise ValueError(f"slot {slot!r} names two templates for {subject!r} subjects")
                provided_subjects.add(subject)
                if template.output is None or template.output.symbol is None:
                    raise ValueError(
                        f"template {provision.template.key!r} provides slot {slot!r}, "
                        "so it must declare output.symbol"
                    )
        # An optional need for a slot the pack also provides means: take what the bound pack
        # has and generate the rest (decision 0014).
        overlap = sorted(
            slot
            for slot in set(self.provides) & set(self.needs)
            if self.needs[slot].strength != "optional"
        )
        if overlap:
            raise ValueError(f"a pack can provide and need slot {overlap[0]!r} only as optional")
