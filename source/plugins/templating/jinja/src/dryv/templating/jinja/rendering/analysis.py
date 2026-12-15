"""Jinja AST demand analysis. No Runtime IR or project filesystem is accessible."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Never

from dryv.engine.contracts.generation.templates import (
    ContextRequirementSet,
    ExactContextRequirement,
    SubtreeContextRequirement,
    TemplateAnalysisResult,
    TemplateDependency,
    TemplateDiagnostic,
    TemplateSnapshot,
    TemplateSourceSpan,
)
from jinja2 import DictLoader, StrictUndefined, Template, nodes
from jinja2.sandbox import SandboxedEnvironment
from jinja2.utils import Namespace

from dryv.templating.jinja import __version__

from .context import JsonObjectView, json_default

_FILTERS = frozenset(
    {
        "abs",
        "capitalize",
        "center",
        "default",
        "d",
        "e",
        "escape",
        "first",
        "float",
        "forceescape",
        "format",
        "int",
        "join",
        "last",
        "length",
        "lower",
        "replace",
        "reverse",
        "round",
        "safe",
        "string",
        "striptags",
        "title",
        "trim",
        "truncate",
        "upper",
        "urlencode",
        "wordcount",
        "wordwrap",
        "tojson",
        "fromjson",
    }
)


@lru_cache(maxsize=128)
def analyze_snapshot(snapshot: TemplateSnapshot) -> TemplateAnalysisResult:
    return JinjaAnalyzer(snapshot).analyze()


class SnapshotEnvironment(SandboxedEnvironment):
    def getattr(self, obj: object, attribute: str) -> object:
        if isinstance(obj, JsonObjectView):
            try:
                return obj[attribute]
            except KeyError:
                return self.undefined(obj=obj, name=attribute)
        result: object = super().getattr(obj, attribute)
        return result


def environment(snapshot: TemplateSnapshot) -> SandboxedEnvironment:
    if (
        snapshot.provider.name != "jinja"
        or snapshot.provider.version != __version__
        or snapshot.provider.helpers_version != "builtin-v1"
    ):
        raise ValueError("unsupported Jinja provider identity")
    options = snapshot.configuration
    result = SnapshotEnvironment(
        loader=DictLoader({r.source: r.content for r in snapshot.resources}),
        undefined=StrictUndefined,
        autoescape=options.autoescape,
        trim_blocks=options.trim_blocks,
        lstrip_blocks=options.lstrip_blocks,
        keep_trailing_newline=options.keep_trailing_newline,
    )
    result.policies["json.dumps_kwargs"] = {"sort_keys": True, "default": json_default}
    result.globals.clear()
    result.globals["namespace"] = Namespace
    result.filters = {key: value for key, value in result.filters.items() if key in _FILTERS}
    # Context values such as operation.persistence.document are JSON text.
    result.filters["fromjson"] = json.loads
    return result


@lru_cache(maxsize=256)
def compiled_template(snapshot: TemplateSnapshot) -> Template:
    """The snapshot's root template, compiled once: snapshots are immutable."""
    return environment(snapshot).get_template(snapshot.root)


@dataclass(frozen=True)
class Macro:
    node: nodes.Macro
    source: str


@dataclass
class Scope:
    aliases: dict[str, tuple[str, ...]] = field(default_factory=dict)
    macros: dict[str, Macro] = field(default_factory=dict)
    namespaces: set[str] = field(default_factory=set)

    # Track only direct argument/field/loop provenance. A global having the
    # same path as a child is not evidence of descent on the next invocation.
    origins: dict[str, frozenset[tuple[str, str]]] = field(default_factory=dict)

    def origins_of(self, node: nodes.Node) -> frozenset[tuple[str, str]]:
        while isinstance(node, nodes.Getattr):
            node = node.node
        return (
            self.origins.get(node.name, frozenset())
            if isinstance(node, nodes.Name)
            else frozenset()
        )

    def child(self) -> Scope:
        return Scope(
            dict(self.aliases), dict(self.macros), set(self.namespaces), dict(self.origins)
        )


class JinjaAnalyzer:
    def __init__(self, snapshot: TemplateSnapshot) -> None:
        self.snapshot = snapshot
        self.environment = environment(snapshot)
        self.resources = {r.source: r for r in snapshot.resources}
        self.exact: set[str] = set()
        self.subtrees: dict[str, str] = {}
        self.dependencies: set[str] = set()
        self.stack: list[str] = []
        self.macro_stack: dict[tuple[str, str], tuple[str, ...]] = {}
        self.diagnostics: list[TemplateDiagnostic] = []

    def fail(self, source: str, node: nodes.Node, message: str) -> Never:
        raise ValueError(f"{source}:{node.lineno}: {message}")

    def tree(self, source: str) -> nodes.Template:
        if source not in self.resources:
            raise ValueError(f"template dependency outside snapshot: {source}")
        if source != self.snapshot.root:
            self.dependencies.add(source)
        return self.environment.parse(self.resources[source].content, name=source)

    def use(self, paths: tuple[str, ...]) -> None:
        self.exact.update(paths)

    def expr(self, node: nodes.Node, scope: Scope, source: str) -> tuple[str, ...]:
        if isinstance(node, nodes.Name):
            return scope.aliases.get(node.name, (node.name,))
        if isinstance(node, nodes.Const):
            return ()
        if isinstance(node, nodes.Getattr):
            if node.attr.startswith("_"):
                self.fail(source, node, "private attributes are forbidden")
            return tuple(f"{p}.{node.attr}" for p in self.expr(node.node, scope, source))
        if isinstance(node, nodes.Getitem):
            paths = self.expr(node.node, scope, source)
            if isinstance(node.arg, nodes.Const) and isinstance(node.arg.value, str):
                return tuple(f"{p}.{node.arg.value}" for p in paths)
            self.use(self.expr(node.arg, scope, source))
            for path in paths:
                reason = "dynamic Jinja subscript requires bounded local fields"
                self.subtrees[path] = reason
                self.diagnostics.append(
                    TemplateDiagnostic(
                        code="template.analysis.subtree",
                        message=reason,
                        severity="warning",
                        path=path,
                        span=TemplateSourceSpan(source=source, line=node.lineno),
                    )
                )
            return ()
        if isinstance(node, nodes.Call):
            name = self.call_name(node.node)
            macro = scope.macros.get(name)
            if macro is None:
                if name == "namespace":
                    if node.args or node.dyn_args is not None or node.dyn_kwargs is not None:
                        self.fail(source, node, "namespace accepts only named static arguments")
                    return tuple(
                        path
                        for keyword in node.kwargs
                        for path in self.expr(keyword.value, scope, source)
                    )
                self.fail(source, node, f"undeclared or opaque helper: {name}")
            key = (macro.source, macro.node.name)
            child = scope.child()
            child.origins.clear()
            for index, parameter in enumerate(macro.node.args):
                argument = (
                    node.args[index]
                    if index < len(node.args)
                    else next((kw.value for kw in node.kwargs if kw.key == parameter.name), None)
                )
                if argument is None:
                    default_index = index - len(macro.node.args) + len(macro.node.defaults)
                    if default_index < 0:
                        self.fail(source, node, "missing macro argument")
                    argument = macro.node.defaults[default_index]
                child.aliases[parameter.name] = self.expr(argument, scope, source)
                child.origins[parameter.name] = scope.origins_of(argument) | {key}
            if node.dyn_args is not None or node.dyn_kwargs is not None:
                self.fail(source, node, "dynamic macro arguments are unsupported")
            # A unary macro may walk a nested value. At a back edge request the
            # child's local subtree, never a broader root or an unrelated object.
            params = macro.node.args
            paths = child.aliases[params[0].name] if len(params) == 1 else ()
            if key in self.macro_stack:
                parent = self.macro_stack[key]
                if (
                    len(parent) != 1
                    or len(paths) != 1
                    or not paths[0].startswith(parent[0] + ".")
                    or len(node.args) != 1
                    or node.kwargs
                    or key not in scope.origins_of(node.args[0])
                ):
                    self.fail(source, node, "recursive macro demand cannot be bounded statically")
                self.subtrees[paths[0]] = "recursive macro on a nested value"
                return ()
            self.macro_stack[key] = paths
            self.walk(macro.node.body, child, macro.source)
            del self.macro_stack[key]
            return ()
        if isinstance(node, nodes.Filter):
            if node.name not in _FILTERS:
                self.fail(source, node, f"undeclared or opaque filter: {node.name}")
            for argument in node.args:
                self.use(self.expr(argument, scope, source))
            for keyword in node.kwargs:
                self.use(self.expr(keyword.value, scope, source))
            if node.node is None:
                self.fail(source, node, "filter blocks are unsupported")
            paths = self.expr(node.node, scope, source)
            self.use(paths)
            return ()
        for child_node in node.iter_child_nodes():
            self.use(self.expr(child_node, scope, source))
        return ()

    def call_name(self, node: nodes.Node) -> str:
        if isinstance(node, nodes.Name):
            return node.name
        if isinstance(node, nodes.Getattr):
            return self.call_name(node.node) + "." + node.attr
        return "<dynamic>"

    def is_namespace_call(self, node: nodes.Node) -> bool:
        return isinstance(node, nodes.Call) and self.call_name(node.node) == "namespace"

    def literal_source(self, node: nodes.Node, source: str) -> str:
        if not isinstance(node, nodes.Const) or not isinstance(node.value, str):
            self.fail(source, node, "template dependency must be a literal supplied resource")
        return node.value

    def resource(self, source: str, scope: Scope) -> None:
        if source in self.stack:
            raise ValueError(f"template dependency cycle: {' -> '.join([*self.stack, source])}")
        self.stack.append(source)
        self.walk(self.tree(source).body, scope, source)
        self.stack.pop()

    def walk(self, body: list[nodes.Node], scope: Scope, source: str) -> None:
        for node in body:
            if isinstance(node, nodes.Macro):
                scope.macros[node.name] = Macro(node, source)
        for node in body:
            if isinstance(node, (nodes.Macro, nodes.TemplateData)):
                continue
            if isinstance(node, nodes.Output):
                for expression in node.nodes:
                    self.use(self.expr(expression, scope, source))
            elif isinstance(node, nodes.Assign):
                if isinstance(node.target, nodes.NSRef):
                    if node.target.name not in scope.namespaces:
                        self.fail(
                            source, node, "only declared namespace attributes may be assigned"
                        )
                    else:
                        self.use(self.expr(node.node, scope, source))
                elif not isinstance(node.target, nodes.Name):
                    self.fail(source, node, "only named alias assignments are supported")
                else:
                    paths = self.expr(node.node, scope, source)
                    scope.origins.pop(node.target.name, None)
                    if self.is_namespace_call(node.node):
                        self.use(paths)
                        scope.namespaces.add(node.target.name)
                        scope.aliases[node.target.name] = ()
                    else:
                        scope.aliases[node.target.name] = paths
            elif isinstance(node, nodes.With):
                child = scope.child()
                for target, value in zip(node.targets, node.values, strict=True):
                    if not isinstance(target, nodes.Name):
                        self.fail(source, target, "with aliases must be named")
                    else:
                        child.origins.pop(target.name, None)
                        child.aliases[target.name] = self.expr(value, scope, source)
                self.walk(node.body, child, source)
            elif isinstance(node, nodes.For):
                if not isinstance(node.target, nodes.Name) or node.recursive:
                    self.fail(source, node, "recursive or destructuring loops are unsupported")
                else:
                    paths = self.expr(node.iter, scope, source)
                    self.use(paths)
                    child = scope.child()
                    child.origins[node.target.name] = scope.origins_of(node.iter)
                    child.aliases[node.target.name] = tuple(p + "[]" for p in paths)
                    child.aliases["loop"] = ()
                    if node.test is not None:
                        self.use(self.expr(node.test, child, source))
                    self.walk(node.body, child, source)
                    self.walk(node.else_, scope.child(), source)
            elif isinstance(node, nodes.If):
                self.use(self.expr(node.test, scope, source))
                branches = [node.body, node.else_, *[branch.body for branch in node.elif_]]
                for branch in node.elif_:
                    self.use(self.expr(branch.test, scope, source))
                scopes: list[Scope] = []
                for branch_body in branches:
                    child = scope.child()
                    self.walk(branch_body, child, source)
                    scopes.append(child)
                for key in set().union(*(set(s.aliases) for s in scopes)):
                    if any(key not in branch.origins for branch in scopes):
                        scope.origins.pop(key, None)
                    scope.aliases[key] = tuple(
                        sorted(
                            {
                                p
                                for s in scopes
                                for p in s.aliases.get(key, scope.aliases.get(key, (key,)))
                            }
                        )
                    )
            elif isinstance(node, nodes.Include):
                if node.ignore_missing:
                    self.fail(source, node, "ignore missing would hide snapshot dependency errors")
                self.resource(
                    self.literal_source(node.template, source),
                    scope.child() if node.with_context else Scope(),
                )
            elif isinstance(node, (nodes.Import, nodes.FromImport)):
                imported_source = self.literal_source(node.template, source)
                if imported_source in self.stack:
                    self.fail(source, node, "template import cycle")
                imported = scope.child() if node.with_context else Scope()
                self.resource(imported_source, imported)
                if isinstance(node, nodes.Import):
                    for name, macro in imported.macros.items():
                        scope.macros[f"{node.target}.{name}"] = macro
                else:
                    for imported_name in node.names:
                        original, alias = (
                            imported_name
                            if isinstance(imported_name, tuple)
                            else (imported_name, imported_name)
                        )
                        if original not in imported.macros:
                            self.fail(source, node, "only declared macros can be imported")
                        scope.macros[alias] = imported.macros[original]
            else:
                self.fail(
                    source, node, f"unsupported analyzable Jinja statement: {type(node).__name__}"
                )

    def analyze(self) -> TemplateAnalysisResult:
        self.resource(self.snapshot.root, Scope())
        return TemplateAnalysisResult(
            identity=self.snapshot.identity,
            requirements=ContextRequirementSet(
                exact=tuple(ExactContextRequirement(path=p) for p in sorted(self.exact)),
                subtree=tuple(
                    SubtreeContextRequirement(path=p, reason=r)
                    for p, r in sorted(self.subtrees.items())
                ),
            ),
            dependencies=tuple(
                TemplateDependency(source=p, digest=self.resources[p].digest)
                for p in sorted(self.dependencies)
            ),
            diagnostics=tuple(self.diagnostics),
        )
