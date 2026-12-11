import { mkdir, readFile, stat, writeFile } from "node:fs/promises";
import path from "node:path";
import YAML from "yaml";
import {
  parseProjectClientSettings,
  parseProjectClientText,
  readProjectClientSettings,
} from "#root/shared/project-config.js";
import type { ConfigChange } from "./configure.ts";
import { stringifyUsageDocument } from "./usage-format.ts";

export const SERVER_MANIFEST_VERSION = "dryv.server/v1alpha1" as const;
const DEFAULT_SERVER_MANIFEST = "dryv.server.yaml";

export interface TemplateServerEndpoint {
  readonly name: string;
  readonly url: string;
}

export type DryvServerKind = "DRYV_API_SERVER" | "TEMPLATE_SERVER";

export interface DryvServerEntry {
  readonly kind: DryvServerKind;
  readonly name: string;
  readonly url: string;
  readonly command: readonly string[];
}

export interface ServerManifest {
  readonly apiVersion: typeof SERVER_MANIFEST_VERSION;
  readonly path: string;
  readonly servers: readonly DryvServerEntry[];
}

export interface ServerDiagnostic {
  readonly code: string;
  readonly severity: "error" | "warning";
  readonly message: string;
  readonly path: string;
}

export interface ServerSetupOptions {
  readonly root: string;
  readonly output: string;
  readonly apiName: string;
  readonly apiUrl: string;
  readonly templates: readonly TemplateServerEndpoint[];
}

function nonEmpty(value: string, field: string): string {
  const trimmed = value.trim();
  if (trimmed === "") throw new Error(`${field} must not be empty`);
  return trimmed;
}

function httpUrl(value: string, field: string): string {
  const text = nonEmpty(value, field);
  let parsed: URL;
  try {
    parsed = new URL(text);
  } catch {
    throw new Error(`${field} must be an absolute http/https URL`);
  }
  if (parsed.protocol !== "http:" && parsed.protocol !== "https:") {
    throw new Error(`${field} must use http or https`);
  }
  return parsed.toString().replace(/\/$/, "");
}

async function _exists(target: string): Promise<boolean> {
  try {
    await stat(target);
    return true;
  } catch {
    return false;
  }
}

function object(value: unknown, field: string): Record<string, unknown> {
  if (value === null || typeof value !== "object" || Array.isArray(value)) {
    throw new Error(`${field} must be an object`);
  }
  return value as Record<string, unknown>;
}

function optionalCommand(value: unknown, field: string): readonly string[] {
  if (value === undefined) return Object.freeze([]);
  if (!Array.isArray(value)) throw new Error(`${field} must be an array`);
  return Object.freeze(
    value.map((item, index) => nonEmpty(String(item), `${field}[${index}]`)),
  );
}

export function defaultStandaloneServerManifestPath(root: string): string {
  return path.join(root, DEFAULT_SERVER_MANIFEST);
}

export function defaultServerManifestPath(root: string): string {
  return path.join(root, "dryv.yaml");
}

export function parseServerManifestText(
  content: string,
  manifestPath: string,
): ServerManifest {
  const data = object(YAML.parse(content), "dryv.server.yaml");
  if (data.apiVersion !== SERVER_MANIFEST_VERSION) {
    throw new Error(
      "dryv.server.yaml must use apiVersion dryv.server/v1alpha1",
    );
  }
  if (Object.hasOwn(data, "kind")) {
    throw new Error(
      "dryv.server.yaml must not use a top-level kind; use servers[]",
    );
  }
  if (!Array.isArray(data.servers))
    throw new Error("dryv.server.yaml servers must be an array");

  const names = new Set<string>();
  const servers = data.servers.map((item, index): DryvServerEntry => {
    const server = object(item, `servers[${index}]`);
    const kind = server.kind;
    if (kind !== "DRYV_API_SERVER" && kind !== "TEMPLATE_SERVER") {
      throw new Error(
        `servers[${index}].kind must be DRYV_API_SERVER or TEMPLATE_SERVER`,
      );
    }
    const name = nonEmpty(String(server.name ?? ""), `servers[${index}].name`);
    if (names.has(name)) throw new Error(`duplicate server name ${name}`);
    names.add(name);
    const command = optionalCommand(
      server.command,
      `servers[${index}].command`,
    );
    if (kind === "DRYV_API_SERVER" && command.length > 0) {
      throw new Error(
        `servers[${index}].command is only valid for TEMPLATE_SERVER`,
      );
    }
    return Object.freeze({
      kind,
      name,
      url: httpUrl(String(server.url ?? ""), `servers[${index}].url`),
      command,
    });
  });

  return Object.freeze({
    apiVersion: SERVER_MANIFEST_VERSION,
    path: manifestPath,
    servers: Object.freeze(servers),
  });
}

export async function readServerManifest(
  manifestPath: string,
): Promise<ServerManifest> {
  const content = await readFile(manifestPath, "utf8");
  if (path.basename(manifestPath) !== "dryv.yaml")
    return parseServerManifestText(content, manifestPath);
  const settings = parseProjectClientText(content);
  const servers: DryvServerEntry[] = [];
  if (settings.servers.api !== undefined)
    servers.push({
      kind: "DRYV_API_SERVER",
      name: "api",
      url: settings.servers.api,
      command: [],
    });
  for (const [name, entry] of Object.entries(settings.servers.templates))
    servers.push({ kind: "TEMPLATE_SERVER", name, ...entry });
  return { apiVersion: SERVER_MANIFEST_VERSION, path: manifestPath, servers };
}

export async function validateServerManifest(manifestPath: string): Promise<{
  readonly manifest: ServerManifest | null;
  readonly diagnostics: readonly ServerDiagnostic[];
}> {
  try {
    const manifest = await readServerManifest(manifestPath);
    const apiCount = manifest.servers.filter(
      (server) => server.kind === "DRYV_API_SERVER",
    ).length;
    const diagnostics: ServerDiagnostic[] = [];
    if (apiCount > 1) {
      diagnostics.push({
        code: "server.api.ambiguous",
        severity: "error",
        message: "server manifest may contain at most one DRYV_API_SERVER",
        path: manifestPath,
      });
    }
    if (
      manifest.servers.length === 0 &&
      path.basename(manifestPath) !== "dryv.yaml"
    ) {
      diagnostics.push({
        code: "server.empty",
        severity: "warning",
        message: "server manifest does not define any servers",
        path: manifestPath,
      });
    }
    return { manifest, diagnostics: Object.freeze(diagnostics) };
  } catch (error: unknown) {
    return {
      manifest: null,
      diagnostics: Object.freeze([
        {
          code: "server.manifest.invalid",
          severity: "error",
          message: error instanceof Error ? error.message : String(error),
          path: manifestPath,
        },
      ]),
    };
  }
}

export async function createTemplateServerSkeleton(
  root: string,
  name: string,
  url: string,
  command: readonly string[],
): Promise<{ readonly manifestPath: string; readonly content: string }> {
  await mkdir(root, { recursive: true });
  const content = buildServerManifest({
    apiName: "local",
    apiUrl: "http://127.0.0.1:8750",
    templates: [{ name, url }],
  });
  const parsed = YAML.parse(content) as Record<string, unknown>;
  const servers = parsed.servers as Array<Record<string, unknown>>;
  servers.shift();
  const templateServer = servers[0];
  if (templateServer === undefined)
    throw new Error("failed to create Template Server manifest");
  if (command.length > 0) templateServer.command = [...command];
  const finalContent = YAML.stringify(parsed);
  const manifestPath = path.join(root, DEFAULT_SERVER_MANIFEST);
  await writeFile(manifestPath, finalContent);
  return { manifestPath, content: finalContent };
}

export function parseTemplateServerEndpoint(
  value: string,
): TemplateServerEndpoint {
  const separator = value.indexOf("=");
  if (separator <= 0 || separator === value.length - 1) {
    throw new Error("--template must use name=https://host");
  }
  return Object.freeze({
    name: nonEmpty(value.slice(0, separator), "template server name"),
    url: httpUrl(value.slice(separator + 1), "template server URL"),
  });
}

export function buildServerManifest(
  options: Omit<ServerSetupOptions, "root" | "output">,
): string {
  const servers: Array<Record<string, unknown>> = [
    {
      kind: "DRYV_API_SERVER",
      name: nonEmpty(options.apiName, "API server name"),
      url: httpUrl(options.apiUrl, "API server URL"),
    },
  ];

  for (const template of [...options.templates].sort((left, right) =>
    left.name.localeCompare(right.name),
  )) {
    servers.push({
      kind: "TEMPLATE_SERVER",
      name: nonEmpty(template.name, "template server name"),
      url: httpUrl(template.url, "template server URL"),
    });
  }

  return YAML.stringify({
    apiVersion: SERVER_MANIFEST_VERSION,
    servers,
  });
}

export async function planServerSetup(
  options: ServerSetupOptions,
): Promise<ConfigChange> {
  if (options.output !== "dryv.yaml")
    throw new Error(
      "project server setup updates dryv.yaml; standalone servers use dryv server init",
    );
  const target = path.join(options.root, "dryv.yaml");
  const document = YAML.parseDocument(await readFile(target, "utf8"));
  if (document.errors.length) throw document.errors[0];
  const data = object(document.toJS() as unknown, "dryv.yaml");
  const current = parseProjectClientSettings(data);
  const templates = { ...current.servers.templates };
  for (const template of options.templates)
    templates[template.name] = {
      url: template.url,
      command: templates[template.name]?.command ?? [],
    };
  data.servers = {
    api: httpUrl(options.apiUrl, "servers.api"),
    ...(Object.keys(templates).length
      ? {
          templates: Object.fromEntries(
            Object.entries(templates).map(([name, server]) => [
              name,
              {
                url: server.url,
                ...(server.command.length
                  ? { command: [...server.command] }
                  : {}),
              },
            ]),
          ),
        }
      : {}),
  };
  parseProjectClientSettings(data);
  document.set("servers", data.servers);
  return {
    path: target,
    exists: true,
    content: stringifyUsageDocument(document),
  };
}

export interface ApiResolution {
  readonly url: string;
  readonly source: "explicit" | "project" | "default";
  readonly manifestPath?: string;
}

export async function resolveApiUrl(
  root: string,
  configuredApi: string,
  defaultApi: string,
  explicit = true,
): Promise<ApiResolution> {
  if (explicit)
    return { url: httpUrl(configuredApi, "API override"), source: "explicit" };
  const settings = readProjectClientSettings(root);
  if (settings.servers.api !== undefined)
    return {
      url: settings.servers.api,
      source: "project",
      manifestPath: path.join(root, "dryv.yaml"),
    };
  return { url: defaultApi, source: "default" };
}
