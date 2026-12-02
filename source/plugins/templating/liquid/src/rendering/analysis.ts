import {
  Liquid,
  Value,
  ForTag,
  AssignTag,
  IfTag,
  UnlessTag,
  IncludeTag,
  RenderTag,
  Output,
  TypeGuards,
  evalQuotedToken,
  type Template,
  type Token,
  type ValueToken,
} from "liquidjs";
import {
  Demands,
  identity,
  type Analysis,
  type Snapshot,
} from "#root/src/protocol/analysis.js";
import type { JsonObject } from "#root/src/protocol/contracts.js";

const FILTERS = new Set([
  "escape",
  "escape_once",
  "upcase",
  "downcase",
  "capitalize",
  "append",
  "prepend",
  "strip",
  "lstrip",
  "rstrip",
  "replace",
  "remove",
  "split",
  "join",
  "size",
  "plus",
  "minus",
  "times",
  "divided_by",
  "modulo",
  "round",
  "floor",
  "ceil",
  "abs",
  "default",
  "json",
  "jsonify",
]);
function environment(snapshot: Snapshot): Liquid {
  const templates: { [name: string]: string } = Object.create(null);
  for (const resource of snapshot.resources)
    templates[resource.source] = resource.content;
  const outputEscape = snapshot.configuration.output_escape;
  const engine = new Liquid({
    templates,
    cache: false,
    strictVariables: true,
    strictFilters: true,
    ownPropertyOnly: true,
    ...(outputEscape === "none" ? {} : { outputEscape }),
  });
  for (const name of Object.keys(engine.filters))
    if (!FILTERS.has(name)) engine.unregisterFilter(name);
  return engine;
}

class Analyzer {
  readonly demands: Demands;
  readonly engine: Liquid;
  readonly stack: string[] = [];
  constructor(snapshot: Snapshot) {
    this.demands = new Demands(snapshot);
    this.engine = environment(snapshot);
  }
  token(
    token: Token | undefined,
    aliases: ReadonlyMap<string, string | undefined>,
  ): string | undefined {
    if (!token) return undefined;
    if (TypeGuards.isPropertyAccessToken(token)) {
      if (token.variable)
        throw new TypeError("computed Liquid receivers are unsupported");
      let path = "";
      for (const [index, prop] of token.props.entries()) {
        let key: string;
        if (TypeGuards.isWordToken(prop)) key = prop.content;
        else if (TypeGuards.isQuotedToken(prop)) key = evalQuotedToken(prop);
        else {
          this.demands.use(this.token(prop, aliases));
          if (!path) throw new TypeError("unbounded dynamic context root");
          this.demands.broad(
            path,
            this.stack.at(-1) ?? "",
            token.getPosition()[0] ?? 1,
          );
          return undefined;
        }
        if (
          key.startsWith("__") ||
          key === "constructor" ||
          key === "prototype"
        )
          throw new TypeError("unsafe context attribute");
        if (index === 0) {
          if (aliases.has(key)) {
            const alias = aliases.get(key);
            if (!alias) return undefined;
            path = alias;
          } else path = key;
        } else path += `.${key}`;
      }
      return path;
    }
    if (TypeGuards.isFilteredValueToken(token)) {
      for (const part of token.initial.postfix)
        this.demands.use(this.token(part, aliases));
      for (const filter of token.filters) {
        if (!FILTERS.has(filter.name))
          throw new TypeError(`opaque or ambient filter: ${filter.name}`);
        for (const arg of filter.args)
          this.demands.use(
            this.token(Array.isArray(arg) ? arg[1] : arg, aliases),
          );
      }
    }
    return undefined;
  }
  argument(
    arg: Value | ValueToken,
    aliases: ReadonlyMap<string, string | undefined>,
  ): string | undefined {
    if (!(arg instanceof Value)) return this.token(arg, aliases);
    const paths = arg.initial.postfix
      .map((p) => this.token(p, aliases))
      .filter((p): p is string => p !== undefined);
    if (
      arg.filters.length === 0 &&
      paths.length === 1 &&
      arg.initial.postfix.length === 1
    )
      return paths[0];
    paths.forEach((p) => {
      this.demands.use(p);
    });
    for (const filter of arg.filters) {
      if (!FILTERS.has(filter.name))
        throw new TypeError(`opaque or ambient filter: ${filter.name}`);
      for (const a of filter.args)
        this.demands.use(this.token(Array.isArray(a) ? a[1] : a, aliases));
    }
    return undefined;
  }
  resource(source: string, aliases: Map<string, string | undefined>): void {
    if (this.stack.includes(source))
      throw new TypeError(
        `template dependency cycle: ${[...this.stack, source].join(" -> ")}`,
      );
    this.stack.push(source);
    this.walk(
      this.engine.parse(this.demands.resource(source).content, source),
      aliases,
    );
    this.stack.pop();
  }
  walk(templates: Template[], aliases: Map<string, string | undefined>): void {
    for (const template of templates) {
      if (template instanceof ForTag) {
        const path = this.argument(template.collection, aliases);
        if (!path)
          throw new TypeError("loop collection must have static provenance");
        this.demands.use(path);
        const child = new Map(aliases);
        child.set(template.variable, `${path}[]`);
        child.set("forloop", undefined);
        this.walk(template.templates, child);
        this.walk(template.elseTemplates, new Map(aliases));
      } else if (template instanceof AssignTag) {
        const name = [...template.localScope()][0]?.content;
        const argument = [...template.arguments()][0];
        if (!name || !argument) throw new TypeError("invalid assign AST");
        aliases.set(name, this.argument(argument, aliases));
      } else if (template instanceof IfTag || template instanceof UnlessTag) {
        for (const arg of template.arguments())
          this.demands.use(this.argument(arg, aliases));
        for (const branch of template.branches)
          this.walk(branch.templates, new Map(aliases));
        this.walk(template.elseTemplates ?? [], new Map(aliases));
      } else if (
        template instanceof IncludeTag ||
        template instanceof RenderTag
      ) {
        const scope = template.partialScope();
        if (!scope) throw new TypeError("dynamic partial cannot be analyzed");
        const child = scope.isolated
          ? new Map<string, string | undefined>()
          : new Map(aliases);
        for (const binding of scope.scope) {
          if (typeof binding === "string")
            throw new TypeError(
              "partial keyword aliases require explicit static provenance",
            );
          child.set(binding[0], this.argument(binding[1], aliases));
        }
        this.resource(scope.name, child);
      } else if (template instanceof Output) {
        for (const arg of template.arguments())
          this.demands.use(this.argument(arg, aliases));
      } else if (TypeGuards.isHTMLToken(template.token)) continue;
      else if (
        TypeGuards.isTagToken(template.token) &&
        ["comment", "raw", "#", "break", "continue"].includes(
          template.token.name,
        )
      )
        continue;
      else throw new TypeError("unsupported analyzable Liquid statement");
    }
  }
}
const cache = new Map<string, Analysis>();
export function analyze(snapshot: Snapshot): Analysis {
  const key = identity(snapshot).digest;
  const hit = cache.get(key);
  if (hit) return hit;
  const analyzer = new Analyzer(snapshot);
  analyzer.resource(snapshot.root, new Map());
  const result = analyzer.demands.result();
  cache.set(key, result);
  if (cache.size > 128) {
    const oldest = cache.keys().next().value;
    if (oldest) cache.delete(oldest);
  }
  return result;
}
export function renderSnapshot(
  snapshot: Snapshot,
  context: JsonObject,
): string {
  analyze(snapshot);
  const root = snapshot.resources.find((r) => r.source === snapshot.root);
  if (!root) throw new TypeError("missing root");
  return String(
    environment(snapshot).parseAndRenderSync(root.content, context),
  );
}
