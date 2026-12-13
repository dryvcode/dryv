import Mustache from "mustache";

import {
  Demands,
  identity,
  type Analysis,
  type Snapshot,
} from "#root/src/protocol/analysis.js";
import type { JsonObject } from "#root/src/protocol/contracts.js";

/** The first segment of every root the Engine's context offers. */
const ROOTS = new Set([
  "application",
  "event",
  "events",
  "expression",
  "expressions",
  "failure",
  "failures",
  "feature",
  "file",
  "group",
  "migration",
  "operation",
  "operations",
  "pack",
  "policies",
  "policy",
  "properties",
  "property",
  "schema",
  "schemas",
  "surface",
  "surfaces",
  "unit",
  "view",
  "views",
  "workflow",
  "workflows",
]);

type Token = readonly unknown[];

/**
 * Mustache looks a name up through every enclosing section, and cannot say which one it means.
 * So a top-level name is read from the root, a section takes everything below its path, and inside
 * a section a name that starts with a context root is read from the root as well.
 */
class Analyzer {
  readonly demands: Demands;
  readonly #sources: string[] = [];
  constructor(snapshot: Snapshot) {
    this.demands = new Demands(snapshot);
  }

  resource(source: string, depth: number): void {
    if (this.#sources.includes(source))
      throw new TypeError(
        `template dependency cycle: ${[...this.#sources, source].join(" -> ")}`,
      );
    this.#sources.push(source);
    this.#walk(Mustache.parse(this.demands.resource(source).content), depth);
    this.#sources.pop();
  }

  #walk(tokens: readonly Token[], depth: number): void {
    for (const token of tokens) {
      const [type, value] = token as [string, string];
      if (type === ">") this.resource(value, depth);
      if (!["name", "&", "#", "^"].includes(type)) continue;
      const parts = value === "." ? [] : value.split(".");
      if (
        parts.some(
          (p) => p.startsWith("__") || p === "constructor" || p === "prototype",
        )
      )
        throw new TypeError("unsafe context attribute");
      const rooted = parts[0] !== undefined && ROOTS.has(parts[0]);
      if (depth === 0 && !rooted && parts.length > 0)
        throw new TypeError(`unknown context root: ${value}`);
      if (rooted) {
        if (type === "#") this.#subtree(value, token);
        else this.demands.use(value);
      }
      if (type === "#" || type === "^")
        this.#walk(
          (token[4] ?? []) as Token[],
          type === "#" ? depth + 1 : depth,
        );
    }
  }

  #subtree(path: string, token: Token): void {
    const reason = "a section reads any field below its path";
    this.demands.subtree.set(path, reason);
    this.demands.diagnostics.push({
      code: "template.analysis.subtree",
      message: reason,
      severity: "warning",
      path,
      span: {
        source: this.#sources.at(-1) ?? "",
        line: this.demands
          .resource(this.#sources.at(-1) ?? "")
          .content.slice(0, token[2] as number)
          .split("\n").length,
        column: 1,
      },
    });
  }
}

const cache = new Map<string, Analysis>();
export function analyze(snapshot: Snapshot): Analysis {
  const key = identity(snapshot).digest;
  const hit = cache.get(key);
  if (hit) return hit;
  const analyzer = new Analyzer(snapshot);
  analyzer.resource(snapshot.root, 0);
  const result = analyzer.demands.result();
  cache.set(key, result);
  if (cache.size > 128) {
    const oldest = cache.keys().next().value;
    if (oldest) cache.delete(oldest);
  }
  return result;
}

/** A name the context does not have is an error, never empty output. */
class StrictContext extends Mustache.Context {
  override lookup(name: string): unknown {
    const value: unknown = super.lookup(name);
    if (value === undefined)
      throw new TypeError(`'${name}' is not in the context`);
    return value;
  }
  override push(view: unknown): StrictContext {
    return new StrictContext(view, this);
  }
}

export function renderSnapshot(
  snapshot: Snapshot,
  context: JsonObject,
): string {
  analyze(snapshot);
  const content = (source: string): string => {
    const resource = snapshot.resources.find((r) => r.source === source);
    if (!resource)
      throw new TypeError(`dependency outside snapshot: ${source}`);
    return resource.content;
  };
  const options = snapshot.configuration.no_escape
    ? { escape: (value: string) => value }
    : {};
  return new Mustache.Writer().render(
    content(snapshot.root),
    new StrictContext(context),
    content,
    options,
  );
}
