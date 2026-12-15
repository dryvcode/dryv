import { lstat, readFile } from "node:fs/promises";
import path from "node:path";
import YAML from "yaml";
import { parseProjectClientSettings } from "#root/shared/project-config.js";
import type {
  GeneratedArtifact,
  VirtualFile,
} from "#root/src/contracts/foundation.js";
import {
  atomicCheckpointWrite,
  portableCheckpointPath,
  safeCheckpointPath,
} from "./checkpoint-objects.ts";
import {
  type ApprovedCheckpoint,
  type CheckpointIndex,
  type CheckpointSettings,
  checkpointDigest,
  checkpointRoot,
  parseCheckpointIndex,
  parseCheckpointSettings,
  readCheckpointIndex,
  withCheckpointLock,
  writeApprovedCheckpoints,
  writeCheckpointObject,
} from "./checkpoints.ts";
import type { BuildSelection } from "./selection.ts";

interface SourceConfiguration {
  readonly name: string;
  readonly type: string;
  readonly path: string;
}
interface AppConfiguration {
  readonly name: string;
  readonly source: string;
  readonly semantic: string;
  readonly packs: readonly string[];
}
interface CheckpointUsage {
  readonly settings: CheckpointSettings;
  readonly sources: readonly SourceConfiguration[];
  readonly apps: readonly AppConfiguration[];
  readonly packPaths: Readonly<Record<string, string>>;
  readonly activeSource: string;
}
function record(value: unknown): Record<string, unknown> {
  if (typeof value !== "object" || value === null || Array.isArray(value))
    throw new TypeError("expected a configuration mapping");
  return value as Record<string, unknown>;
}
function text(value: unknown, label: string): string {
  if (typeof value !== "string" || !value)
    throw new TypeError(`invalid ${label}`);
  return value;
}
function reference(value: unknown, prefix: string): string {
  const ref = text(record(value).$ref, "reference");
  if (!ref.startsWith(prefix))
    throw new TypeError(`reference must start with ${prefix}`);
  return ref.slice(prefix.length);
}
function usage(content: string): CheckpointUsage {
  const data = record(YAML.parse(content));
  const sources = record(data.sources);
  const authoring = Object.entries(record(sources.authoring)).map(
    ([name, value]) => {
      const source = record(value);
      return {
        name,
        type: text(source.type, "authoring type"),
        path: text(source.path, "authoring path"),
      };
    },
  );
  const apps = Object.entries(record(data.applications ?? {})).map(
    ([name, value]) => {
      const app = record(value);
      for (const key of ["authoring", "application"])
        if (app[key] === undefined)
          throw new TypeError(
            `dryv.yaml: applications.${name} requires \`${key}\``,
          );
      if (!Array.isArray(app.packs))
        throw new TypeError("application packs must be an array");
      return {
        name,
        source: reference(app.authoring, "#/sources/authoring/"),
        semantic: reference(app.application, "#/applications/"),
        packs: app.packs.map((pack) => reference(pack, "#/packs/")),
      };
    },
  );
  const declaredPacks = record(data.packs ?? {});
  const enabledApps = apps.map((app) => ({
    ...app,
    packs: app.packs.filter(
      (name) => record(declaredPacks[name]).enabled !== false,
    ),
  }));
  const packSources = record(sources.packs);
  const packPaths: Record<string, string> = {};
  for (const [name, value] of Object.entries(declaredPacks)) {
    const activation = record(value);
    const selected = record(activation.source);
    const sourceName = reference(activation.source, "#/sources/packs/");
    const source = record(packSources[sourceName]);
    if (typeof source.path === "string")
      packPaths[name] = path.posix.normalize(
        path.posix.join(source.path, text(selected.path, "pack path")),
      );
  }
  return {
    settings: parseCheckpointSettings(
      data.checkpoints,
      parseProjectClientSettings(data).workspace.path,
    ),
    sources: authoring,
    apps: enabledApps,
    packPaths,
    activeSource: reference(
      record(data.authoring).source,
      "#/sources/authoring/",
    ),
  };
}
export function checkpointSettingsFromUsage(
  content: string,
): CheckpointSettings {
  return usage(content).settings;
}

export function irSourcePaths(content: string): readonly SourceConfiguration[] {
  return usage(content).sources.filter((source) => source.type === "ir");
}
export function sourceNamesForPacks(
  content: string,
  packs: readonly string[],
): ReadonlySet<string> {
  const config = usage(content);
  const document = record(YAML.parse(content));
  const activations = record(document.packs ?? {});
  return new Set(
    packs.map((name) => {
      const app = config.apps.find((app) => app.packs.includes(name));
      if (app) return app.source;
      const pack = record(activations[name]);
      return pack.authoring === undefined
        ? config.activeSource
        : reference(pack.authoring, "#/sources/authoring/");
    }),
  );
}

export async function invalidateSuccessfulGeneration(
  root: string,
): Promise<void> {
  const config = usage(await readFile(path.join(root, "dryv.yaml"), "utf8"));
  const directory = await checkpointRoot(root, config.settings);
  await withCheckpointLock(directory, () =>
    atomicCheckpointWrite(
      directory,
      "successful.json",
      JSON.stringify({ version: "dryv.checkpoint/v1alpha1", scopes: {} }),
    ),
  );
}

export function primaryAuthoringSource(content: string): string {
  return usage(content).activeSource;
}

function under(file: string, directory: string): boolean {
  return (
    directory === "." ||
    file === directory ||
    file.startsWith(`${directory.replace(/\/$/, "")}/`)
  );
}
async function currentDigest(root: string, file: string): Promise<string> {
  return checkpointDigest(await readFile(await safeCheckpointPath(root, file)));
}

export interface CaptureSuccessfulGeneration {
  readonly root: string;
  readonly files: readonly VirtualFile[];
  readonly artifacts: readonly GeneratedArtifact[];
  readonly packs: readonly string[];
  readonly ir: Readonly<
    Record<
      string,
      { readonly content: string; readonly format: "json" | "yaml" | "jsonl" }
    >
  >;
  readonly selection: BuildSelection;
  readonly evidence: string;
}
export async function recordSuccessfulGeneration(
  run: CaptureSuccessfulGeneration,
): Promise<void> {
  const usageText = await readFile(path.join(run.root, "dryv.yaml"), "utf8");
  const config = usage(usageText);
  const directory = await checkpointRoot(run.root, config.settings);
  await withCheckpointLock(directory, async () => {
    const sources: Record<string, string> = {};
    const sourceFormats: Record<string, "json" | "yaml" | "jsonl"> = {};
    for (const [name, value] of Object.entries(run.ir)) {
      sources[name] = await writeCheckpointObject(directory, value.content);
      sourceFormats[name] = value.format;
    }
    const managed = run.artifacts.filter(
      (artifact) =>
        artifact.ownership === "managed" && artifact.action !== "delete",
    );
    const outputPaths = new Set(run.artifacts.map((artifact) => artifact.path));
    const tracked = new Map(
      managed.map((artifact) => [artifact.path, artifact.pack]),
    );
    for (const file of config.settings.track) tracked.set(file, null);
    const files = [];
    for (const [file, pack] of [...tracked].sort(([a], [b]) =>
      a.localeCompare(b),
    )) {
      if (/(^|\/)\.env($|\.)|\.(pem|key)$/.test(file))
        throw new TypeError(`credential files cannot be checkpointed: ${file}`);
      const bytes = await readFile(await safeCheckpointPath(run.root, file));
      const artifact = managed.find((artifact) => artifact.path === file);
      files.push({
        path: portableCheckpointPath(file),
        pack,
        digest: await writeCheckpointObject(directory, bytes),
        generatedDigest:
          artifact === undefined || artifact.content === null
            ? null
            : checkpointDigest(artifact.content),
      });
    }
    const inputs = [{ path: "dryv.yaml", digest: checkpointDigest(usageText) }];
    for (const file of run.files) {
      if (
        file.path === "dryv.yaml" ||
        outputPaths.has(file.path) ||
        config.settings.track.includes(file.path) ||
        under(file.path, config.settings.path)
      )
        continue;
      if (
        !config.sources.some(
          (source) =>
            nameInSources(source.name, sources) &&
            under(file.path, source.path),
        ) &&
        !Object.entries(config.packPaths).some(
          ([pack, root]) => run.packs.includes(pack) && under(file.path, root),
        )
      )
        continue;
      // Retain hashes, never arbitrary source contents or ambient environment values.
      try {
        if (
          !(await lstat(await safeCheckpointPath(run.root, file.path))).isFile()
        )
          continue;
        const current = await currentDigest(run.root, file.path);
        if (current !== checkpointDigest(file.content))
          throw new Error(
            `generation input changed during generation: ${file.path}`,
          );
        inputs.push({ path: file.path, digest: current });
      } catch (error: unknown) {
        if (
          !(
            error instanceof Error &&
            "code" in error &&
            error.code === "ENOENT"
          )
        )
          throw error;
      }
    }
    const packs = [...new Set(run.packs)].sort();
    const apps = config.apps.filter((app) =>
      app.packs.some((pack) => packs.includes(pack)),
    );
    const scopedInputs = (
      sourceNames: ReadonlySet<string>,
      packNames: readonly string[],
    ) =>
      inputs.filter(
        (input) =>
          input.path === "dryv.yaml" ||
          config.sources.some(
            (source) =>
              sourceNames.has(source.name) && under(input.path, source.path),
          ) ||
          packNames.some((pack) => {
            const root = config.packPaths[pack];
            return root !== undefined && under(input.path, root);
          }),
      );
    const completed: Record<string, ApprovedCheckpoint> = {};
    const candidate: ApprovedCheckpoint = {
      scope: "project",
      apps: apps.map((app) => app.name).sort(),
      stores: [...run.selection.stores].sort(),
      packs,
      sources,
      sourceFormats,
      inputs: inputs.sort((a, b) => a.path.localeCompare(b.path)),
      files,
      evidenceDigest: await writeCheckpointObject(directory, run.evidence),
    };
    if (
      !run.selection.apps.length &&
      !run.selection.packs.length &&
      !run.selection.stores.length
    )
      completed.project = candidate;
    for (const app of apps) {
      if (app.packs.some((pack) => !packs.includes(pack))) continue;
      const source = sources[app.source];
      const sourceFormat = sourceFormats[app.source];
      if (source === undefined || sourceFormat === undefined)
        throw new Error(
          `successful generation omitted Runtime IR source: ${app.source}`,
        );
      const scope = `app:${app.source}:${app.semantic}`;
      completed[scope] = {
        ...candidate,
        scope,
        apps: [app.name],
        packs: [...app.packs].sort(),
        sources: { [app.source]: source },
        sourceFormats: { [app.source]: sourceFormat },
        inputs: scopedInputs(new Set([app.source]), app.packs),
        files: files.filter(
          (file) => file.pack === null || app.packs.includes(file.pack),
        ),
      };
    }
    // A store checkpoint requires all configured persistence activations for that store.
    const raw = record(YAML.parse(usageText));
    const configuredPacks = Object.entries(record(raw.packs ?? {})).map(
      ([name, value]) => ({ name, data: record(value) }),
    );
    const storeNames = Object.keys(record(raw.stores ?? {}));
    for (const name of storeNames) {
      const required = configuredPacks
        .filter(
          (pack) =>
            pack.data.enabled !== false &&
            pack.data.store !== undefined &&
            reference(pack.data.store, "#/stores/") === name,
        )
        .map((pack) => pack.name);
      if (!required.length || required.some((pack) => !packs.includes(pack)))
        continue;
      const scope = `store:${name}`;
      const requiredSources = sourceNamesForPacks(usageText, required);
      if (requiredSources.size !== 1)
        throw new Error(
          `store ${name} must have one canonical authoring owner`,
        );
      const storeSources = Object.fromEntries(
        Object.entries(sources).filter(([source]) =>
          requiredSources.has(source),
        ),
      );
      const storeFormats = Object.fromEntries(
        Object.entries(sourceFormats).filter(([source]) =>
          requiredSources.has(source),
        ),
      );
      completed[scope] = {
        ...candidate,
        scope,
        stores: [name],
        packs: required.sort(),
        sources: storeSources,
        sourceFormats: storeFormats,
        inputs: scopedInputs(requiredSources, required),
        files: files.filter(
          (file) => file.pack === null || required.includes(file.pack),
        ),
      };
    }
    const index = parseCheckpointIndex({
      version: "dryv.checkpoint/v1alpha1",
      scopes: completed,
    });
    await atomicCheckpointWrite(
      directory,
      "successful.json",
      `${JSON.stringify(index, null, 2)}\n`,
    );
  });
}
function nameInSources(
  name: string,
  sources: Readonly<Record<string, string>>,
): boolean {
  return Object.hasOwn(sources, name);
}

async function readSuccess(directory: string): Promise<CheckpointIndex> {
  // Nothing was ever recorded: report that, not the missing state directory.
  if (!(await lstat(directory).catch(() => null)))
    return parseCheckpointIndex({
      version: "dryv.checkpoint/v1alpha1",
      scopes: {},
    });
  return parseCheckpointIndex(
    JSON.parse(
      await readFile(
        await safeCheckpointPath(directory, "successful.json"),
        "utf8",
      ),
    ),
  );
}
export interface CheckpointStatus {
  readonly scope: string;
  readonly status: "stale" | "approved";
  readonly changed: readonly string[];
}
export interface CheckpointApproval {
  readonly approved: readonly string[];
}
export async function checkpointCommand(
  root: string,
  action: "approve" | "status",
  selected: {
    readonly apps?: readonly string[];
    readonly stores?: readonly string[];
  } = {},
): Promise<readonly CheckpointStatus[] | CheckpointApproval> {
  const config = usage(await readFile(path.join(root, "dryv.yaml"), "utf8"));
  const directory = await checkpointRoot(root, config.settings, false);
  if (selected.apps?.length && selected.stores?.length)
    throw new Error(
      "choose application scopes or store scopes for checkpoint commands",
    );
  for (const name of selected.apps ?? [])
    if (!config.apps.some((app) => app.name === name))
      throw new Error(`unknown application: ${name}`);
  const matches = (scope: ApprovedCheckpoint) =>
    selected.apps?.length
      ? scope.scope.startsWith("app:") &&
        scope.apps.some((app) => selected.apps?.includes(app))
      : selected.stores?.length
        ? scope.scope.startsWith("store:") &&
          scope.stores.some((store) => selected.stores?.includes(store))
        : true;
  if (action === "status") {
    const index = await readCheckpointIndex(directory);
    return Promise.all(
      Object.values(index.scopes)
        .filter(matches)
        .map(async (scope) => {
          const changed = [];
          for (const input of [...scope.inputs, ...scope.files]) {
            try {
              if ((await currentDigest(root, input.path)) !== input.digest)
                changed.push(input.path);
            } catch (error: unknown) {
              if (
                error instanceof Error &&
                "code" in error &&
                error.code === "ENOENT"
              )
                changed.push(input.path);
              else throw error;
            }
          }
          return {
            scope: scope.scope,
            status: changed.length ? ("stale" as const) : ("approved" as const),
            changed: [...new Set(changed)].sort(),
          };
        }),
    );
  }
  const successful = await readSuccess(directory);
  const candidates = Object.values(successful.scopes).filter(
    (scope) =>
      matches(scope) &&
      (selected.apps?.length ||
        selected.stores?.length ||
        scope.scope === "project"),
  );
  for (const name of selected.apps ?? [])
    if (!candidates.some((scope) => scope.apps.includes(name)))
      throw new Error(
        `no complete successful generation matches application ${name}; generate all its enabled packs first`,
      );
  for (const name of selected.stores ?? [])
    if (!candidates.some((scope) => scope.stores.includes(name)))
      throw new Error(
        `no complete successful generation matches store ${name}; generate its complete persistence outputs first`,
      );
  if (!candidates.length)
    throw new Error(
      "no complete successful generation matches this approval scope; generate and run configured checks first",
    );
  for (const candidate of candidates) {
    for (const file of [...candidate.inputs, ...candidate.files])
      if ((await currentDigest(root, file.path)) !== file.digest)
        throw new Error(
          `cannot approve: ${file.path} changed after successful generation; regenerate and check first`,
        );
  }
  await writeApprovedCheckpoints(directory, candidates);
  return { approved: candidates.map((candidate) => candidate.scope) };
}
