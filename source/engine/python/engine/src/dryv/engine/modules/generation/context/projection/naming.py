from __future__ import annotations

from dataclasses import dataclass, field

from dryv.engine.modules.generation.context.models import ContextTypeRef
from dryv.engine.modules.generation.planning.resolution.naming import NameVariant, name_variant

from .models import ProjectedField, ProjectedObject, ProjectedScalar
from .requests import RequestedField, RequestedRoot, requested_children

_NAME_VARIANTS: dict[str, NameVariant] = {
    "raw": "raw",
    "local": "local",
    "qualified": "qualified",
    "camel": "camel",
    "pascal": "pascal",
    "snake": "snake",
    "kebab": "kebab",
    "constant": "constant",
    "title": "title",
}


@dataclass(slots=True)
class NameProjector:
    _cache: dict[tuple[str, NameVariant], str] = field(default_factory=dict)

    def value(self, name: str, variant: NameVariant) -> str:
        key = (name, variant)
        cached = self._cache.get(key)
        if cached is not None:
            return cached
        resolved = name_variant(name, variant)
        if resolved is None:
            if variant != "qualified":
                raise ValueError(
                    f"name variant {variant!r} is unavailable for semantic name {name!r}"
                )
            resolved = name_variant(name, "local")
            if resolved is None:
                raise RuntimeError("local name variant must always resolve")
        self._cache[key] = resolved
        return resolved

    def project(
        self, name: str, request: RequestedField | RequestedRoot, *, owner: str | None = None
    ) -> ProjectedObject:
        fields: list[ProjectedField] = []
        for child in requested_children(request, ContextTypeRef("name")):
            variant = _NAME_VARIANTS.get(child.name)
            if variant is None:
                raise ValueError(f"unsupported NameContext field {child.name!r}")
            fields.append(
                ProjectedField(
                    variant,
                    ProjectedScalar(
                        name_variant(name, variant, owner) or self.value(name, variant)
                    ),
                )
            )
        return ProjectedObject(tuple(sorted(fields, key=lambda item: item.name)))
