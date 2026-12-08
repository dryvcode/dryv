"""Retained state for one explicit Dryv template-server session."""

from __future__ import annotations

from dataclasses import dataclass, field

from dryv.api.contracts.plugins.templates import TemplatePut


@dataclass(frozen=True, slots=True)
class StoredTemplate:
    template_id: str
    content: str


@dataclass(slots=True)
class TemplateServerSession:
    session_id: str
    client_id: str
    _templates: list[StoredTemplate] = field(default_factory=list)

    def put_template(self, template: TemplatePut) -> None:
        for index, stored in enumerate(self._templates):
            if stored.template_id == template.template_id:
                self._templates[index] = StoredTemplate(template.template_id, template.content)
                return
        self._templates.append(StoredTemplate(template.template_id, template.content))

    def template_content(self, template_id: str) -> str:
        for template in self._templates:
            if template.template_id == template_id:
                return template.content
        raise KeyError(template_id)

    def clear(self) -> None:
        self._templates.clear()
