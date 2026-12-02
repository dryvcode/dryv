import Handlebars from "handlebars";
import {
  Demands,
  identity,
  type Analysis,
  type Snapshot,
} from "#root/src/protocol/analysis.js";
import type { JsonObject } from "#root/src/protocol/contracts.js";

interface Frame {
  readonly current: string;
  readonly aliases: ReadonlyMap<string, string | undefined>;
}

class Analyzer extends Handlebars.Visitor {
  readonly demands: Demands;
  readonly frames: Frame[] = [{ current: "", aliases: new Map() }];
  readonly sources: string[] = [];
  private value: string | undefined;
  constructor(snapshot: Snapshot) {
    super();
    this.demands = new Demands(snapshot);
  }
  read(node: hbs.AST.Node): string | undefined {
    const before = this.value;
    this.value = undefined;
    this.accept(node);
    const result = this.value;
    this.value = before;
    return result;
  }
  override PathExpression(node: hbs.AST.PathExpression): void {
    if (node.data && node.parts[0] !== "root") return;
    const frame = this.frames[this.frames.length - 1 - node.depth];
    if (!frame) throw new TypeError("path escapes context stack");
    const parts = [...node.parts];
    let base = frame.current;
    if (node.data) {
      parts.shift();
      base = "";
    } else if (parts[0] && frame.aliases.has(parts[0])) {
      const alias = parts.shift();
      if (alias === undefined) return;
      base = frame.aliases.get(alias) ?? "";
      if (!base) return;
    }
    if (
      parts.some(
        (p) => p.startsWith("__") || p === "constructor" || p === "prototype",
      )
    )
      throw new TypeError("unsafe context attribute");
    this.value = [base, ...parts].filter(Boolean).join(".") || undefined;
  }
  override SubExpression(node: hbs.AST.SubExpression): void {
    if (node.path.original !== "lookup" || node.params.length !== 2)
      throw new TypeError(`opaque or undeclared helper: ${node.path.original}`);
    const object = node.params[0];
    const key = node.params[1];
    if (!object || !key) throw new TypeError("lookup requires two arguments");
    const base = this.read(object);
    if (!base) throw new TypeError("lookup requires a context object");
    if (
      key.type === "StringLiteral" &&
      "value" in key &&
      typeof key.value === "string"
    ) {
      this.value = `${base}.${key.value}`;
      return;
    }
    this.demands.use(this.read(key));
    this.demands.broad(base, this.sources.at(-1) ?? "", node.loc.start.line);
  }
  override MustacheStatement(node: hbs.AST.MustacheStatement): void {
    if (node.params.length || node.hash?.pairs.length) {
      if (
        node.path.type !== "PathExpression" ||
        !("original" in node.path) ||
        node.path.original !== "lookup"
      )
        throw new TypeError("opaque or undeclared helper");
      const object = node.params[0];
      const key = node.params[1];
      if (!object || !key || node.params.length !== 2)
        throw new TypeError("invalid lookup");
      const base = this.read(object);
      if (!base) throw new TypeError("lookup requires context");
      if (
        key.type === "StringLiteral" &&
        "value" in key &&
        typeof key.value === "string"
      )
        this.demands.use(`${base}.${key.value}`);
      else {
        this.demands.use(this.read(key));
        this.demands.broad(
          base,
          this.sources.at(-1) ?? "",
          node.loc.start.line,
        );
      }
    } else this.demands.use(this.read(node.path));
  }
  override BlockStatement(node: hbs.AST.BlockStatement): void {
    const name = node.path.original;
    if (!["each", "with", "if", "unless"].includes(name))
      throw new TypeError(`unsupported block helper: ${name}`);
    const paths = node.params.map((p) => this.read(p));
    paths.forEach((p) => {
      this.demands.use(p);
    });
    node.hash?.pairs.forEach((p) => {
      this.demands.use(this.read(p.value));
    });
    if (name === "each" || name === "with") {
      const path = paths[0];
      if (!path)
        throw new TypeError("block context must have static provenance");
      const current = path + (name === "each" ? "[]" : "");
      const aliases = new Map(this.frames.at(-1)?.aliases);
      node.program.blockParams?.forEach((p, i) => {
        aliases.set(p, i === 0 ? current : undefined);
      });
      this.frames.push({ current, aliases });
      this.accept(node.program);
      this.frames.pop();
    } else this.accept(node.program);
    if (node.inverse) this.accept(node.inverse);
  }
  override PartialStatement(node: hbs.AST.PartialStatement): void {
    if (
      node.name.type !== "PathExpression" ||
      !("original" in node.name) ||
      typeof node.name.original !== "string"
    )
      throw new TypeError("dynamic partial is unsupported");
    if (node.params.length > 1)
      throw new TypeError("partial accepts one context");
    const current = node.params[0]
      ? this.read(node.params[0])
      : this.frames.at(-1)?.current;
    const aliases = new Map(this.frames.at(-1)?.aliases);
    node.hash?.pairs.forEach((p) => {
      aliases.set(p.key, this.read(p.value));
    });
    this.frames.push({ current: current ?? "", aliases });
    this.resource(node.name.original);
    this.frames.pop();
  }
  override Decorator(): void {
    throw new TypeError("decorators are not hermetic declared helpers");
  }
  override DecoratorBlock(): void {
    throw new TypeError("decorators are unsupported");
  }
  override PartialBlockStatement(): void {
    throw new TypeError("partial blocks are unsupported");
  }
  resource(source: string): void {
    if (this.sources.includes(source))
      throw new TypeError(
        `template dependency cycle: ${[...this.sources, source].join(" -> ")}`,
      );
    this.sources.push(source);
    this.accept(Handlebars.parse(this.demands.resource(source).content));
    this.sources.pop();
  }
}

const cache = new Map<string, Analysis>();
export function analyze(snapshot: Snapshot): Analysis {
  const key = identity(snapshot).digest;
  const hit = cache.get(key);
  if (hit) return hit;
  const analyzer = new Analyzer(snapshot);
  analyzer.resource(snapshot.root);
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
  const environment = Handlebars.create();
  for (const resource of snapshot.resources)
    environment.registerPartial(resource.source, resource.content);
  const root = snapshot.resources.find((r) => r.source === snapshot.root);
  if (!root) throw new TypeError("missing snapshot root");
  return environment.compile<JsonObject>(root.content, {
    strict: true,
    knownHelpersOnly: true,
    noEscape: snapshot.configuration.no_escape,
  })(context, {
    allowProtoMethodsByDefault: false,
    allowProtoPropertiesByDefault: false,
    allowCallsToHelperMissing: false,
  });
}
