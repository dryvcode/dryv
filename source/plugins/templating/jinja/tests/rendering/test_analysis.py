from __future__ import annotations

import json
from pathlib import Path

import pytest
from dryv.engine.contracts.generation.templates import (
    RendererProvider,
    TemplateResource,
    TemplateSnapshot,
)
from jinja2 import UndefinedError

from dryv.templating.jinja import __version__
from dryv.templating.jinja.rendering.analysis import JinjaAnalyzer, analyze_snapshot, environment


def snapshot(content: str, extra: tuple[TemplateResource, ...] = ()) -> TemplateSnapshot:
    return TemplateSnapshot(
        provider=RendererProvider(name="jinja", version=__version__),
        root="root.j2",
        resources=tuple(
            sorted((TemplateResource.create("root.j2", content), *extra), key=lambda r: r.source)
        ),
    )


def paths(content: str) -> set[str]:
    return {r.path for r in JinjaAnalyzer(snapshot(content)).analyze().requirements.exact}


def test_alias_loops_conditions_and_macros() -> None:
    assert paths(
        "{% macro fieldname(f) %}{{ f.name.snake }}{% endmacro %}{% set fields = schema.fields %}{% for f in fields %}{% if f.optional %}{{ file.symbol }}{% endif %}{{ fieldname(f) }}{% endfor %}"
    ) == {"schema.fields", "schema.fields[].optional", "file.symbol", "schema.fields[].name.snake"}


def test_emits_the_canonical_requirements_shared_by_renderer_families() -> None:
    result = JinjaAnalyzer(
        snapshot(
            "{% for field in schema.fields %}"
            "{{ field.name.snake }}{{ field.optional }}{{ file.symbol }}"
            "{% endfor %}"
        )
    ).analyze()
    assert [item.path for item in result.requirements.exact] == [
        "file.symbol",
        "schema.fields",
        "schema.fields[].name.snake",
        "schema.fields[].optional",
    ]


def test_nested_with_and_filters() -> None:
    assert paths(
        "{% with e = property.enum %}{% for v in e.values %}{{ v.name.constant|lower }}{% endfor %}{% endwith %}"
    ) == {"property.enum.values", "property.enum.values[].name.constant"}


def test_jinja_namespace_is_available_and_does_not_add_context_requirements() -> None:
    s = snapshot(
        "{% set state = namespace(first=true) %}"
        "{% if not state.first %}unexpected{% endif %}"
        "{% set state.first = false %}{{ schema.name.raw }}"
    )
    assert {item.path for item in JinjaAnalyzer(s).analyze().requirements.exact} == {
        "schema.name.raw"
    }
    assert (
        environment(s).get_template(s.root).render(schema={"name": {"raw": "Account"}}) == "Account"
    )


def test_static_import_and_include_closure() -> None:
    s = snapshot(
        '{% import "macro.j2" as m %}{{ m.name(schema) }}{% include "part.j2" %}',
        (
            TemplateResource.create(
                "macro.j2", "{% macro name(s) %}{{ s.name.pascal }}{% endmacro %}"
            ),
            TemplateResource.create("part.j2", "{{ file.symbols.model }}"),
        ),
    )
    result = JinjaAnalyzer(s).analyze()
    assert {r.path for r in result.requirements.exact} == {
        "schema.name.pascal",
        "file.symbols.model",
    }
    assert [d.source for d in result.dependencies] == ["macro.j2", "part.j2"]


def test_dynamic_local_access_is_explicit_bounded_requirement() -> None:
    result = JinjaAnalyzer(snapshot("{{ schema.fields[key] }}")).analyze()
    assert result.requirements.subtree[0].path == "schema.fields"
    assert result.diagnostics[0].severity == "warning"


@pytest.mark.parametrize(
    "content",
    [
        "{{ hidden(schema) }}",
        "{{ schema.name|random }}",
        "{% include resource %}",
        "{{ schema.__class__ }}",
    ],
)
def test_opaque_and_ambient_constructs_fail_analysis(content: str) -> None:
    with pytest.raises(ValueError):
        JinjaAnalyzer(snapshot(content)).analyze()


def test_cycle_and_outside_resources_fail() -> None:
    for content in ('{% include "root.j2" %}', '{% include "missing.j2" %}'):
        with pytest.raises(ValueError):
            JinjaAnalyzer(snapshot(content)).analyze()


def test_render_is_strict_and_snapshot_only() -> None:
    s = snapshot("{{ file.symbol }}")
    compiled = environment(s).get_template(s.root)
    with pytest.raises(UndefinedError):
        compiled.render({})
    assert compiled.render(file={"symbol": "UserDto"}) == "UserDto"


def test_rich_context_conformance_matches_every_analysed_renderer() -> None:
    conformance = Path(__file__).resolve().parents[3] / "_conformance"
    result = analyze_snapshot(snapshot((conformance / "rich-context.j2").read_text()))
    paths = [item.path for item in result.requirements.exact]
    leaves = [
        path
        for path in paths
        if not any(
            other != path and (other.startswith(path + ".") or other.startswith(path + "["))
            for other in paths
        )
    ]
    expected = json.loads((conformance / "rich-context.expected.json").read_text())
    assert sorted(leaves) == sorted(expected)
    assert result.requirements.subtree == ()


def test_snapshot_tojson_serializes_canonical_nested_examples() -> None:
    from dryv.api.plugins.templates import parse_json_object

    from dryv.templating.jinja.rendering.context import JsonObjectView

    s = snapshot("{{ schema.examples | tojson }}")
    examples = [{"name": "Jirani <shop>", "flags": [True, None]}]
    context = JsonObjectView(parse_json_object({"schema": {"examples": examples}}))
    output = environment(s).get_template(s.root).render(context)
    assert json.loads(output) == examples
    assert "<shop>" not in output


def test_recursive_macro_requests_only_the_nested_value() -> None:
    template = snapshot(
        "{% macro visit(t) %}{{ t.kind }}{% for f in t.fields %}"
        "{{ visit(f.type) }}{% endfor %}{% endmacro %}{{ visit(schema.root) }}"
    )
    result = analyze_snapshot(template)
    assert [d.path for d in result.requirements.subtree] == ["schema.root.fields[].type"]
    assert (
        environment(template)
        .get_template(template.root)
        .render(
            schema={
                "root": {"kind": "object", "fields": [{"type": {"kind": "leaf", "fields": []}}]}
            }
        )
        == "objectleaf"
    )


@pytest.mark.parametrize("argument", ["t", "schema.fields", "other.child", "t.child|first", "42"])
def test_recursive_macro_requires_static_descent_from_its_argument(argument: str) -> None:
    template = snapshot(
        "{% macro visit(t) %}{{ visit(" + argument + ") }}{% endmacro %}{{ visit(schema) }}"
    )
    with pytest.raises(ValueError, match="recursive macro"):
        analyze_snapshot(template)
