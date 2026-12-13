import { createHash } from "node:crypto";

export interface Provider {
  readonly name: string;
  readonly version: string;
  readonly analysis: boolean;
  readonly strict: boolean;
  readonly hermetic: boolean;
  readonly helpers_version: string;
}
export interface Configuration {
  readonly no_escape: boolean;
  readonly autoescape: boolean;
  readonly trim_blocks: boolean;
  readonly lstrip_blocks: boolean;
  readonly keep_trailing_newline: boolean;
  readonly output_escape: "none" | "escape" | "json";
}
export interface Resource {
  readonly source: string;
  readonly content: string;
  readonly digest: string;
}
export interface Snapshot {
  readonly version: "dryv.templates/v1alpha1";
  readonly vocabulary: "dryv.context/v1alpha1";
  readonly provider: Provider;
  readonly configuration: Configuration;
  readonly root: string;
  readonly resources: readonly Resource[];
}
export interface Identity {
  readonly digest: string;
}
export interface Requirement {
  readonly path: string;
}
export interface SubtreeRequirement extends Requirement {
  readonly reason: string;
}
export interface Diagnostic {
  readonly code: string;
  readonly message: string;
  readonly severity: "warning" | "error" | "info";
  readonly path: string | null;
  readonly span: {
    readonly source: string;
    readonly line: number;
    readonly column: number;
  } | null;
}
export interface Analysis {
  readonly version: "dryv.templates/v1alpha1";
  readonly identity: Identity;
  readonly requirements: {
    readonly version: "dryv.context-requirements/v1alpha1";
    readonly exact: readonly Requirement[];
    readonly subtree: readonly SubtreeRequirement[];
  };
  readonly dependencies: readonly {
    readonly source: string;
    readonly digest: string;
  }[];
  readonly diagnostics: readonly Diagnostic[];
}

export function digest(content: string): string {
  return `sha256:${createHash("sha256").update(content, "utf8").digest("hex")}`;
}
function canonical(value: unknown): string {
  if (value === null || typeof value !== "object") return JSON.stringify(value);
  if (Array.isArray(value)) return `[${value.map(canonical).join(",")}]`;
  return (
    "{" +
    Object.keys(value)
      .sort()
      .map((k) => `${JSON.stringify(k)}:${canonical(Reflect.get(value, k))}`)
      .join(",") +
    "}"
  );
}
export function identity(snapshot: Snapshot): Identity {
  return { digest: digest(canonical(snapshot)) };
}
function record(value: unknown): object {
  if (value === null || typeof value !== "object" || Array.isArray(value))
    throw new TypeError("expected protocol object");
  return value;
}
function get(value: object, key: string): unknown {
  return Reflect.get(value, key);
}
function text(value: unknown): string {
  if (typeof value !== "string")
    throw new TypeError("expected protocol string");
  return value;
}
function bool(value: unknown): boolean {
  if (typeof value !== "boolean")
    throw new TypeError("expected protocol boolean");
  return value;
}
function keys(value: object, expected: readonly string[]): void {
  if (Object.keys(value).sort().join(",") !== [...expected].sort().join(","))
    throw new TypeError("unexpected or missing protocol fields");
}
export function parseSnapshot(raw: unknown, renderer: string): Snapshot {
  const s = record(raw);
  keys(s, [
    "version",
    "vocabulary",
    "provider",
    "configuration",
    "root",
    "resources",
  ]);
  if (
    get(s, "version") !== "dryv.templates/v1alpha1" ||
    get(s, "vocabulary") !== "dryv.context/v1alpha1"
  )
    throw new TypeError("unsupported protocol or vocabulary version");
  const p = record(get(s, "provider"));
  keys(p, [
    "name",
    "version",
    "analysis",
    "strict",
    "hermetic",
    "helpers_version",
  ]);
  const provider: Provider = {
    name: text(get(p, "name")),
    version: text(get(p, "version")),
    analysis: bool(get(p, "analysis")),
    strict: bool(get(p, "strict")),
    hermetic: bool(get(p, "hermetic")),
    helpers_version: text(get(p, "helpers_version")),
  };
  if (
    provider.name !== renderer ||
    provider.version !== "0.0.0" ||
    provider.helpers_version !== "builtin-v1" ||
    !provider.analysis ||
    !provider.strict ||
    !provider.hermetic
  )
    throw new TypeError("incompatible provider identity");
  const c = record(get(s, "configuration"));
  keys(c, [
    "no_escape",
    "autoescape",
    "trim_blocks",
    "lstrip_blocks",
    "keep_trailing_newline",
    "output_escape",
  ]);
  const outputEscape = get(c, "output_escape");
  if (
    outputEscape !== "none" &&
    outputEscape !== "escape" &&
    outputEscape !== "json"
  )
    throw new TypeError("invalid escape configuration");
  const configuration: Configuration = {
    no_escape: bool(get(c, "no_escape")),
    autoescape: bool(get(c, "autoescape")),
    trim_blocks: bool(get(c, "trim_blocks")),
    lstrip_blocks: bool(get(c, "lstrip_blocks")),
    keep_trailing_newline: bool(get(c, "keep_trailing_newline")),
    output_escape: outputEscape,
  };
  const rs = get(s, "resources");
  if (!Array.isArray(rs)) throw new TypeError("resources must be an array");
  const resources: Resource[] = rs.map((raw: unknown) => {
    const r = record(raw);
    keys(r, ["source", "content", "digest"]);
    const resource = {
      source: text(get(r, "source")),
      content: text(get(r, "content")),
      digest: text(get(r, "digest")),
    };
    if (
      resource.digest !== digest(resource.content) ||
      resource.source.includes("\\") ||
      resource.source.split("/").some((p) => ["", ".", ".."].includes(p))
    )
      throw new TypeError("unsafe resource or digest mismatch");
    return Object.freeze(resource);
  });
  if (
    resources.map((r) => r.source).join("\n") !==
    [...new Set(resources.map((r) => r.source))].sort().join("\n")
  )
    throw new TypeError("resources must be unique and sorted");
  const root = text(get(s, "root"));
  if (!resources.some((r) => r.source === root))
    throw new TypeError("missing root resource");
  return Object.freeze({
    version: "dryv.templates/v1alpha1",
    vocabulary: "dryv.context/v1alpha1",
    provider: Object.freeze(provider),
    configuration: Object.freeze(configuration),
    root,
    resources: Object.freeze(resources),
  });
}
export class Demands {
  readonly exact = new Set<string>();
  readonly subtree = new Map<string, string>();
  readonly dependencies = new Set<string>();
  readonly diagnostics: Diagnostic[] = [];
  readonly snapshot: Snapshot;
  constructor(snapshot: Snapshot) {
    this.snapshot = snapshot;
  }
  use(path: string | undefined): void {
    if (path) this.exact.add(path);
  }
  broad(path: string, source: string, line: number): void {
    const reason = "dynamic lookup requires bounded local context fields";
    this.subtree.set(path, reason);
    this.diagnostics.push({
      code: "template.analysis.subtree",
      message: reason,
      severity: "warning",
      path,
      span: { source, line, column: 1 },
    });
  }
  resource(source: string): Resource {
    const r = this.snapshot.resources.find((r) => r.source === source);
    if (!r) throw new TypeError(`dependency outside snapshot: ${source}`);
    if (source !== this.snapshot.root) this.dependencies.add(source);
    return r;
  }
  result(): Analysis {
    return {
      version: "dryv.templates/v1alpha1",
      identity: identity(this.snapshot),
      requirements: {
        version: "dryv.context-requirements/v1alpha1",
        exact: [...this.exact].sort().map((path) => ({ path })),
        subtree: [...this.subtree]
          .sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0))
          .map(([path, reason]) => ({ path, reason })),
      },
      dependencies: [...this.dependencies]
        .sort()
        .map((source) => ({ source, digest: this.resource(source).digest })),
      diagnostics: this.diagnostics,
    };
  }
}
