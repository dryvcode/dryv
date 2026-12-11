import { randomUUID } from "node:crypto";
import { mkdir, readFile, rm, stat, writeFile } from "node:fs/promises";
import os from "node:os";
import path from "node:path";

import YAML from "yaml";

import type { DryvApiClient } from "#root/src/api/client.js";
import type {
  PackDeveloperResult,
  PackDeveloperTestResult,
} from "#root/src/contracts/developer.js";
import { GeneratedArtifact } from "#root/src/contracts/foundation.js";
import {
  BinaryResourceFile,
  type ResourceFile,
  TextResourceFile,
} from "#root/src/resources/contracts.js";
import {
  collectResourceDirectory,
  normalizeDeclaredRelativePath,
} from "#root/src/resources/files.js";
import {
  type ActionReporter,
  applyFileActions,
  runFinalActions,
} from "#root/src/workspace/actions.js";
import {
  applyArtifactChanges,
  inspectArtifactChanges,
} from "#root/src/workspace/artifacts.js";

export interface LocalPackDeveloperInput {
  readonly root: string;
  readonly manifest: string;
  readonly files: readonly (TextResourceFile | BinaryResourceFile)[];
  readonly byteLength: number;
}

export interface PackManifestSummary {
  readonly key: string;
  readonly source: string;
  readonly layout: string;
  readonly plugins: readonly {
    readonly name: string;
    readonly version: string | null;
    readonly extensions: readonly string[];
  }[];
}

function prefixedFile(
  file: ResourceFile,
): TextResourceFile | BinaryResourceFile {
  const resourcePath = `pack/${file.path}`;
  if (file.kind === "text") {
    return new TextResourceFile(
      resourcePath,
      file.content,
      file.sha256,
      file.size,
    );
  }
  return new BinaryResourceFile(
    resourcePath,
    file.content,
    file.sha256,
    file.size,
  );
}

export async function loadLocalPackDeveloperInput(
  target: string,
): Promise<LocalPackDeveloperInput> {
  const collected = await collectResourceDirectory(target);
  const manifest = collected.files.find(
    (file) => file.path === "dryv.pack.yaml",
  );
  if (manifest?.kind !== "text")
    throw new TypeError("dryv.pack.yaml must be UTF-8 text");
  return Object.freeze({
    root: collected.root,
    manifest: manifest.content,
    files: Object.freeze(collected.files.map(prefixedFile)),
    byteLength: collected.byteLength,
  });
}

export function inspectPackManifest(content: string): PackManifestSummary {
  const value = YAML.parse(content) as unknown;
  if (value === null || typeof value !== "object" || Array.isArray(value)) {
    throw new TypeError("dryv.pack.yaml must contain an object");
  }
  const data = value as Record<string, unknown>;
  if (typeof data.key !== "string" || typeof data.source !== "string") {
    throw new TypeError("dryv.pack.yaml must contain key and source");
  }
  const plugins = Array.isArray(data.plugins)
    ? data.plugins.map((item, index) => {
        if (item === null || typeof item !== "object" || Array.isArray(item)) {
          throw new TypeError(`plugins[${index}] must be an object`);
        }
        const plugin = item as Record<string, unknown>;
        if (typeof plugin.name !== "string") {
          throw new TypeError(`plugins[${index}].name must be a string`);
        }
        const extensions =
          plugin.extensions === undefined
            ? []
            : Array.isArray(plugin.extensions) &&
                plugin.extensions.every((entry) => typeof entry === "string")
              ? (plugin.extensions as string[])
              : (() => {
                  throw new TypeError(
                    `plugins[${index}].extensions must be strings`,
                  );
                })();
        return Object.freeze({
          name: plugin.name,
          version: typeof plugin.version === "string" ? plugin.version : null,
          extensions: Object.freeze([...extensions]),
        });
      })
    : [];
  return Object.freeze({
    key: data.key,
    source: data.source,
    layout: typeof data.layout === "string" ? data.layout : "inject",
    plugins: Object.freeze(plugins),
  });
}

function developerFiles(input: LocalPackDeveloperInput) {
  return input.files.map((file) => ({
    kind: file.kind,
    path: file.path,
    content: file.content,
  }));
}

export async function validateLocalPack(
  client: DryvApiClient,
  target: string,
): Promise<{
  readonly input: LocalPackDeveloperInput;
  readonly result: PackDeveloperResult;
}> {
  const input = await loadLocalPackDeveloperInput(target);
  const result = await client.validatePackDeveloper({
    requestId: randomUUID(),
    files: developerFiles(input),
    packRoot: "pack",
    scenario: "complete",
  });
  return { input, result };
}

export async function testLocalPack(
  client: DryvApiClient,
  target: string,
): Promise<{
  readonly input: LocalPackDeveloperInput;
  readonly result: PackDeveloperTestResult;
}> {
  const input = await loadLocalPackDeveloperInput(target);
  const result = await client.testPackDeveloper({
    requestId: randomUUID(),
    files: developerFiles(input),
    packRoot: "pack",
    scenario: "complete",
  });
  return { input, result };
}

export interface LocalPackTestExecution {
  readonly input: LocalPackDeveloperInput;
  readonly result: PackDeveloperTestResult;
  readonly outputRoot: string;
  readonly actionFailures: readonly string[];
}

function decodePackArtifact(
  artifact: PackDeveloperTestResult["artifacts"][number],
): GeneratedArtifact {
  const content =
    artifact.kind === "text"
      ? artifact.content
      : new Uint8Array(Buffer.from(artifact.content, "base64"));
  return new GeneratedArtifact(
    artifact.id,
    artifact.path,
    "write",
    content,
    [],
    artifact.kind,
    artifact.ownership,
    artifact.pack,
    artifact.artifact,
    artifact.role,
  );
}

function safePackDirectory(value: string): string {
  return value.replace(/[^A-Za-z0-9._-]+/g, "_");
}

export async function executeLocalPackTest(
  client: DryvApiClient,
  target: string,
  options: {
    readonly actions?: boolean;
    readonly reporter?: ActionReporter;
  } = {},
): Promise<LocalPackTestExecution> {
  const tested = await testLocalPack(client, target);
  const packKey = tested.result.packKey ?? path.basename(tested.input.root);
  const outputRoot = path.join(
    os.tmpdir(),
    "dryv",
    safePackDirectory(packKey),
    randomUUID(),
  );
  await rm(outputRoot, { recursive: true, force: true });
  await mkdir(outputRoot, { recursive: true });

  if (!tested.result.valid) {
    return Object.freeze({
      ...tested,
      outputRoot,
      actionFailures: Object.freeze([]),
    });
  }

  let artifacts = tested.result.artifacts.map(decodePackArtifact);
  const failures: string[] = [];
  if (options.actions !== false) {
    const staged = await applyFileActions(
      outputRoot,
      artifacts,
      tested.result.actions,
      options.reporter,
    );
    artifacts = [...staged.artifacts];
    failures.push(
      ...staged.failures.map(
        (failure) =>
          `${failure.action.id}: ${failure.output || `exit ${failure.exitCode}`}`,
      ),
    );
  }

  const changes = await inspectArtifactChanges(outputRoot, artifacts);
  await applyArtifactChanges(outputRoot, changes);

  if (options.actions !== false && failures.length === 0) {
    const finalFailures = await runFinalActions(
      outputRoot,
      tested.result.actions,
      options.reporter,
    );
    failures.push(
      ...finalFailures.map(
        (failure) =>
          `${failure.action.id}: ${failure.output || `exit ${failure.exitCode}`}`,
      ),
    );
  }

  return Object.freeze({
    ...tested,
    outputRoot,
    actionFailures: Object.freeze(failures),
  });
}

export interface PackInitOptions {
  readonly key?: string;
  readonly title?: string;
  readonly version?: string;
  readonly layout?: "inject" | "unit";
  readonly source?: string;
  readonly renderer?: string;
  readonly rendererVersion?: string;
  readonly extensions?: readonly string[];
  readonly starterSubject?: string;
}

export async function createPackSkeleton(
  target: string,
  options: PackInitOptions = {},
): Promise<{
  readonly root: string;
  readonly manifestPath: string;
  readonly key: string;
}> {
  const root = path.resolve(target);
  try {
    const info = await stat(root);
    if (!info.isDirectory())
      throw new TypeError(`pack target is not a directory: ${target}`);
    const existing = await readFile(
      path.join(root, "dryv.pack.yaml"),
      "utf8",
    ).catch(() => null);
    if (existing !== null) throw new TypeError("dryv.pack.yaml already exists");
  } catch (error: unknown) {
    if (
      !(error instanceof Error) ||
      !("code" in error) ||
      (error as NodeJS.ErrnoException).code !== "ENOENT"
    ) {
      throw error;
    }
    await mkdir(root, { recursive: true });
  }

  const fallback = path
    .basename(root)
    .toLowerCase()
    .replace(/[^a-z0-9._-]+/g, "-")
    .replace(/^-+|-+$/g, "");
  const key = options.key ?? fallback;
  if (!/^[A-Za-z0-9][A-Za-z0-9._-]*$/.test(key)) {
    throw new TypeError("pack key must use letters, numbers, '.', '_' or '-'");
  }
  const layout = options.layout ?? "inject";
  const source = options.source ?? "templates";
  const sourceParts = normalizeDeclaredRelativePath(source, "pack source");
  if (sourceParts.length === 0)
    throw new TypeError("pack source must name a directory");
  const extensions = [...new Set(options.extensions ?? [])];
  if (
    extensions.some(
      (extension) => !/^\.[A-Za-z0-9][A-Za-z0-9._-]*$/.test(extension),
    )
  ) {
    throw new TypeError(
      "renderer extensions must begin with '.' and use portable characters",
    );
  }
  if (
    options.starterSubject !== undefined &&
    (options.renderer === undefined || extensions.length === 0)
  ) {
    throw new TypeError(
      "--starter-subject requires --renderer and at least one --extension",
    );
  }

  const manifestValue: Record<string, unknown> = {
    version: "dryv.pack/v1alpha1",
    key,
    source,
    info: {
      title: options.title ?? key,
      version: options.version ?? "0.0.1",
    },
    layout,
    ...(options.renderer === undefined
      ? {}
      : {
          plugins: [
            {
              name: options.renderer,
              ...(options.rendererVersion === undefined
                ? {}
                : { version: options.rendererVersion }),
              ...(extensions.length === 0 ? {} : { extensions }),
            },
          ],
        }),
    ...(layout === "unit"
      ? {
          inputs: {
            package_name: {
              type: "string",
              required: true,
              description: "Generated package name.",
            },
          },
          package: {
            name: { $ref: "#/inputs/package_name" },
          },
        }
      : {}),
  };
  if (options.starterSubject !== undefined) {
    manifestValue.selections = {
      starter: {
        subject: options.starterSubject,
        scope: "each",
      },
    };
    manifestValue.templates = {
      starter: {
        $ref: "#/selections/starter",
        output: {
          name: "$(subject.name.kebab)",
        },
      },
    };
  }

  const manifest = YAML.stringify(manifestValue);
  const sourceRoot = path.join(root, ...sourceParts);
  await mkdir(sourceRoot, { recursive: true });
  const manifestPath = path.join(root, "dryv.pack.yaml");
  await writeFile(manifestPath, manifest, { flag: "wx" });

  if (options.starterSubject === undefined) {
    await writeFile(
      path.join(sourceRoot, "README.md"),
      "Add pack resources here. Declare semantic templates in dryv.pack.yaml before using {template} markers.\n",
      { flag: "wx" },
    );
  } else {
    const starterRoot = path.join(sourceRoot, "{starter}");
    await mkdir(starterRoot, { recursive: true });
    await writeFile(
      path.join(starterRoot, `$(name).txt${extensions[0]}`),
      "Generated by the Dryv starter template.\n",
      { flag: "wx" },
    );
  }
  return Object.freeze({ root, manifestPath, key });
}
