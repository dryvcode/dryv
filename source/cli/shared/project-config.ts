/** Client-owned project settings shared by the CLI and editor. */
import { lstatSync, readFileSync, realpathSync } from "node:fs";
import path from "node:path";
import ignore from "ignore";
import YAML from "yaml";

export interface ProjectTemplateServer {
  readonly url: string;
  readonly command: readonly string[];
}
export interface ProjectClientSettings {
  readonly workspace: { readonly path: string };
  readonly servers: {
    readonly api?: string;
    readonly templates: Readonly<Record<string, ProjectTemplateServer>>;
  };
  readonly ignore: readonly string[];
}

function object(value: unknown, label: string): Record<string, unknown> {
  if (value === null || typeof value !== "object" || Array.isArray(value))
    throw new TypeError(`${label} must be a mapping`);
  return value as Record<string, unknown>;
}
function keys(
  value: Record<string, unknown>,
  allowed: readonly string[],
  label: string,
): void {
  for (const key of Object.keys(value))
    if (!allowed.includes(key)) throw new TypeError(`unknown ${label}.${key}`);
}
export function workspacePath(value: unknown = "dryv"): string {
  if (
    typeof value !== "string" ||
    !value ||
    value.trim() !== value ||
    value.includes("\\") ||
    value.includes("\0") ||
    /^[A-Za-z]:/.test(value) ||
    value.split("/").some((part) => !part || part === "." || part === "..")
  )
    throw new TypeError(
      "workspace.path must be a contained portable project-relative directory",
    );
  return value;
}
function url(value: unknown, label: string): string {
  if (typeof value !== "string" || !value.trim())
    throw new TypeError(`${label} must be an absolute http/https URL`);
  let parsed: URL;
  try {
    parsed = new URL(value);
  } catch {
    throw new TypeError(`${label} must be an absolute http/https URL`);
  }
  if (!["http:", "https:"].includes(parsed.protocol))
    throw new TypeError(`${label} must use http or https`);
  if (parsed.username || parsed.password)
    throw new TypeError(`${label} must not contain credentials`);
  return parsed.toString().replace(/\/$/, "");
}
export function parseProjectClientSettings(
  value: unknown,
): ProjectClientSettings {
  const document = object(value, "dryv.yaml");
  const workspace = object(document.workspace ?? {}, "workspace");
  keys(workspace, ["path"], "workspace");
  const servers = object(document.servers ?? {}, "servers");
  keys(servers, ["api", "templates"], "servers");
  const templates: Record<string, ProjectTemplateServer> = {};
  for (const [name, raw] of Object.entries(
    object(servers.templates ?? {}, "servers.templates"),
  )) {
    if (!/^[a-z][a-z0-9-]*$/.test(name))
      throw new TypeError(`invalid Template Server name ${name}`);
    const entry = object(raw, `servers.templates.${name}`);
    keys(entry, ["url", "command"], `servers.templates.${name}`);
    const command = entry.command ?? [];
    if (
      !Array.isArray(command) ||
      command.some((arg) => typeof arg !== "string" || !arg.trim())
    )
      throw new TypeError(
        `servers.templates.${name}.command must be an argv array of non-empty strings`,
      );
    templates[name] = {
      url: url(entry.url, `servers.templates.${name}.url`),
      command: command as string[],
    };
  }
  const ignore = document.ignore ?? [];
  if (
    !Array.isArray(ignore) ||
    ignore.some((pattern) => typeof pattern !== "string" || !pattern.trim())
  )
    throw new TypeError(
      "ignore must be an array of non-empty gitignore-style patterns",
    );
  return {
    workspace: { path: workspacePath(workspace.path) },
    servers: {
      ...(servers.api === undefined
        ? {}
        : { api: url(servers.api, "servers.api") }),
      templates,
    },
    ignore: ignore as string[],
  };
}
export function parseProjectClientText(text: string): ProjectClientSettings {
  return parseProjectClientSettings(YAML.parse(text) as unknown);
}
/** Check existing ancestors before any client creates or reads tooling files. */
export function safeToolingPath(root: string, relative: string): string {
  workspacePath(relative);
  const canonicalRoot = realpathSync(root);
  let current = canonicalRoot;
  for (const part of relative.split("/")) {
    current = path.join(current, part);
    try {
      if (lstatSync(current).isSymbolicLink())
        throw new TypeError(
          `Dryv tooling path must not traverse symlinks: ${relative}`,
        );
    } catch (error) {
      if (
        !(error instanceof Error && "code" in error && error.code === "ENOENT")
      )
        throw error;
    }
  }
  return current;
}
export function readProjectClientSettings(root: string): ProjectClientSettings {
  let text: string;
  try {
    text = readFileSync(path.join(root, "dryv.yaml"), "utf8");
  } catch (error) {
    if (error instanceof Error && "code" in error && error.code === "ENOENT")
      return parseProjectClientSettings({});
    throw error;
  }
  const settings = parseProjectClientText(text);
  safeToolingPath(root, settings.workspace.path);
  return settings;
}
export function projectApiUrl(
  root: string,
  explicit: string | undefined,
  fallback: string,
): string {
  return explicit !== undefined
    ? url(explicit, "API override")
    : (readProjectClientSettings(root).servers.api ?? fallback);
}

/** Explicitly requested resources must not bypass project privacy exclusions. */
export function assertProjectResourceIncluded(
  root: string,
  relative: string,
): void {
  const settings = readProjectClientSettings(root);
  const matcher = ignore()
    .add(`${settings.workspace.path}/staging/`)
    .add([...settings.ignore]);
  if (matcher.ignores(relative))
    throw new TypeError(
      `Required resource ${relative} is excluded by ignore in dryv.yaml; adjust the project configuration`,
    );
}
