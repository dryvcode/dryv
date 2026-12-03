import { randomUUID } from "node:crypto";
import {
  lstat,
  mkdir,
  readFile,
  rename,
  rm,
  writeFile,
} from "node:fs/promises";
import path from "node:path";
import YAML from "yaml";
import { parseProjectClientSettings } from "#root/shared/project-config.js";

export type RuntimeIrFormat = "yaml" | "json" | "jsonl";

export interface RuntimeIrOutput {
  readonly directory: string;
  readonly name: string;
  readonly formats: readonly RuntimeIrFormat[];
}

export interface RuntimeIrOverrideOptions {
  readonly out?: string;
  readonly name?: string;
  readonly formats?: readonly RuntimeIrFormat[];
}

export interface WrittenRuntimeIrFile {
  readonly format: RuntimeIrFormat;
  readonly path: string;
}

const ALL_FORMATS: readonly RuntimeIrFormat[] = ["yaml", "json", "jsonl"];

function object(value: unknown): Record<string, unknown> | null {
  return typeof value === "object" && value !== null && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : null;
}

function stringValue(value: unknown): string | null {
  return typeof value === "string" && value.trim() !== "" ? value : null;
}

function formatsValue(value: unknown): readonly RuntimeIrFormat[] {
  if (!Array.isArray(value) || value.length === 0) return ALL_FORMATS;
  const formats: RuntimeIrFormat[] = [];
  for (const item of value) {
    if (item !== "yaml" && item !== "json" && item !== "jsonl") {
      throw new Error(`unsupported Runtime IR format: ${String(item)}`);
    }
    if (!formats.includes(item)) formats.push(item);
  }
  return formats;
}

function containedProjectPath(
  root: string,
  relativePath: string,
  label: string,
): string {
  if (path.isAbsolute(relativePath))
    throw new Error(`${label} must be project-relative`);
  const absolute = path.resolve(root, ...relativePath.split("/"));
  const relative = path.relative(root, absolute);
  if (
    relative === ".." ||
    relative.startsWith(`..${path.sep}`) ||
    path.isAbsolute(relative)
  ) {
    throw new Error(`${label} must stay inside the project root`);
  }
  return absolute;
}

export async function runtimeIrOutputFromUsage(
  root: string,
  overrides: RuntimeIrOverrideOptions = {},
  source?: string,
): Promise<RuntimeIrOutput> {
  const usage = YAML.parse(
    await readFile(path.join(root, "dryv.yaml"), "utf8"),
  ) as unknown;
  const document = object(usage);
  const destinations = object(document?.destinations);
  const ir = object(destinations?.ir);
  const activation = object(document?.authoring);
  const activeRef = stringValue(object(activation?.source)?.$ref);
  const sourceRef =
    source === undefined ? activeRef : `#/sources/authoring/${source}`;
  const explicitRef =
    source === undefined
      ? stringValue(object(activation?.destination)?.$ref)
      : null;
  const bound = Object.values(ir ?? {}).find(
    (entry) =>
      stringValue(object(object(entry)?.authoring)?.$ref) === sourceRef,
  );
  const main =
    explicitRef === null
      ? object(bound ?? (source === undefined ? ir?.main : undefined))
      : object(ir?.[explicitRef.slice("#/destinations/ir/".length)]);
  if (source !== undefined && main === null && overrides.out === undefined) {
    throw new Error(
      `Authoring source ${source} needs an explicit Runtime IR destination`,
    );
  }
  const configuredPath =
    stringValue(main?.path) ??
    `${parseProjectClientSettings(usage).workspace.path}/ir`;
  const configuredName = stringValue(main?.name) ?? "dryv.ir";
  const configuredFormats = formatsValue(main?.formats);
  const directory = containedProjectPath(
    root,
    overrides.out ?? configuredPath,
    "Runtime IR output path",
  );
  const name = overrides.name ?? configuredName;
  validateOutputName(name);
  return {
    directory,
    name,
    formats:
      overrides.formats !== undefined && overrides.formats.length > 0
        ? [...new Set(overrides.formats)]
        : configuredFormats,
  };
}

export async function runtimeIrOutputsForSources(
  root: string,
): Promise<Readonly<Record<string, RuntimeIrOutput>>> {
  // Outputs for IR destinations bound to a declared authoring source.
  const usage = YAML.parse(
    await readFile(path.join(root, "dryv.yaml"), "utf8"),
  ) as unknown;
  const document = object(usage);
  const destinations = object(document?.destinations);
  const ir = object(destinations?.ir);
  const outputs: Record<string, RuntimeIrOutput> = {};
  for (const [destinationName, entry] of Object.entries(ir ?? {})) {
    const destination = object(entry);
    if (destination === null) continue;
    const authoring = object(destination.authoring);
    const ref = stringValue(authoring?.$ref);
    if (ref === null || !ref.startsWith("#/sources/authoring/")) continue;
    const sourceName = ref.slice("#/sources/authoring/".length);
    if (sourceName === "" || sourceName in outputs) continue;
    const name = stringValue(destination.name) ?? "dryv.ir";
    validateOutputName(name);
    outputs[sourceName] = {
      directory: containedProjectPath(
        root,
        stringValue(destination.path) ??
          `${parseProjectClientSettings(usage).workspace.path}/ir`,
        `Runtime IR output path for destination ${destinationName}`,
      ),
      name,
      formats: formatsValue(destination.formats),
    };
  }
  return outputs;
}

function validateOutputName(name: string): void {
  if (
    !name ||
    name.includes("/") ||
    name.includes("\\") ||
    name === "." ||
    name === ".."
  ) {
    throw new Error("Runtime IR output name must be a base filename");
  }
}

async function validateOutputPath(
  root: string,
  output: RuntimeIrOutput,
): Promise<void> {
  validateOutputName(output.name);
  const relative = path.relative(root, output.directory);
  containedProjectPath(root, relative, "Runtime IR output path");
  let current = root;
  for (const segment of relative.split(path.sep).filter(Boolean)) {
    current = path.join(current, segment);
    try {
      if ((await lstat(current)).isSymbolicLink()) {
        throw new Error("Runtime IR output path must not traverse a symlink");
      }
    } catch (error) {
      if ((error as NodeJS.ErrnoException).code !== "ENOENT") throw error;
    }
  }
}

export async function validateRuntimeIrOutputs(
  root: string,
  outputs: readonly RuntimeIrOutput[],
): Promise<void> {
  const targets = new Set<string>();
  for (const output of outputs) {
    await validateOutputPath(root, output);
    for (const format of output.formats) {
      const target = path.join(output.directory, `${output.name}.${format}`);
      if (targets.has(target))
        throw new Error(`Runtime IR outputs collide at ${target}`);
      targets.add(target);
    }
  }
}

async function atomicWrite(target: string, content: Uint8Array): Promise<void> {
  await mkdir(path.dirname(target), { recursive: true });
  const temporary = path.join(
    path.dirname(target),
    `.${path.basename(target)}.${randomUUID()}.tmp`,
  );
  try {
    await writeFile(temporary, content);
    await rename(temporary, target);
  } finally {
    await rm(temporary, { force: true });
  }
}

export async function downloadRuntimeIr(
  api: string,
  sessionId: string,
  buildId: string,
  format: RuntimeIrFormat,
): Promise<Uint8Array> {
  const url = new URL(
    `/v1/builds/${encodeURIComponent(sessionId)}/${encodeURIComponent(buildId)}/ir.${format}`,
    api,
  );
  const response = await fetch(url);
  if (!response.ok) {
    const detail = (await response.text()).trim();
    throw new Error(
      `Runtime IR export failed with HTTP ${response.status}${detail ? `: ${detail}` : ""}`,
    );
  }
  return new Uint8Array(await response.arrayBuffer());
}

export async function writeRuntimeIrBuild(
  api: string,
  root: string,
  sessionId: string,
  buildId: string,
  output: RuntimeIrOutput,
): Promise<readonly WrittenRuntimeIrFile[]> {
  await validateOutputPath(root, output);
  const written: WrittenRuntimeIrFile[] = [];
  for (const format of output.formats) {
    const target = path.join(output.directory, `${output.name}.${format}`);
    await atomicWrite(
      target,
      await downloadRuntimeIr(api, sessionId, buildId, format),
    );
    written.push({
      format,
      path: path.relative(root, target).split(path.sep).join("/"),
    });
  }
  return written;
}
