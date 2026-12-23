import { randomUUID } from "node:crypto";
import chalk from "chalk";
import { type Command, Option } from "commander";
import {
  type AuthoredSourceBuildRef,
  type AuthoringBuildReference,
  DryvApiClient,
} from "#root/src/api/client.js";
import { connectProjectSession } from "#root/src/api/project-session.js";
import type { DryvClientSession } from "#root/src/api/session.js";
import type {
  AuthoringReporter,
  SourceAuthoringBuild,
} from "#root/src/authoring/build.js";
import type { RuntimeIrFormat } from "#root/src/authoring/ir-output.js";
import { getDefaultApiUrl } from "#root/src/cli/defaults.js";
import {
  defaultInteractionPolicy,
  selectPrompt,
} from "#root/src/cli/interaction.js";
import { printWorkspaceSummary } from "#root/src/cli/output.js";
import type {
  DiffMode,
  GenerationReporter,
} from "#root/src/cli/reporting/generation.js";
import type { GenerationEvidence } from "#root/src/contracts/api.js";
import { EngineRequest } from "#root/src/contracts/foundation.js";
import { JsonObject } from "#root/src/contracts/json.js";
import { ensureEngine } from "#root/src/engine/throwaway.js";
import { materializeUsagePacks } from "#root/src/resources/materialize.js";
import type { ConflictResolution } from "#root/src/workspace/artifacts.js";
import type {
  BuildCacheMode,
  BuildDefaultAction,
  InitAuthor,
} from "#root/src/workspace/configure.js";
import type { DriftFact } from "#root/src/workspace/drift.js";
import {
  loadDryvWorkspace,
  type WorkspaceSnapshot,
} from "#root/src/workspace/loader.js";
import { withBuildSelection } from "#root/src/workspace/selection.js";
import {
  type ApiResolution,
  resolveApiUrl,
} from "#root/src/workspace/server.js";
import { readLastAppliedReceipt } from "#root/src/workspace/state.js";

export interface InfoCommandOptions {
  readonly api: string;
  readonly root?: string;
  readonly json?: boolean;
}

export interface BuildCommandOptions extends InfoCommandOptions {
  readonly root: string;
  readonly yes: boolean;
  readonly input: boolean;
  readonly json: boolean;
  readonly irOut?: string;
  readonly irName?: string;
  readonly irFormat: readonly RuntimeIrFormat[];
}

export interface WatchCommandOptions extends InfoCommandOptions {
  readonly root: string;
  readonly system: boolean;
  readonly fromNow: boolean;
}

export interface CommonCommandOptions extends InfoCommandOptions {
  readonly app?: readonly string[];
  readonly pack?: readonly string[];
  readonly store?: readonly string[];
  readonly withDependencies?: boolean;
  readonly root: string;
  readonly maxFileSizeMb: number;
  readonly exclude: readonly string[];
  readonly yes: boolean;
  readonly input: boolean;
  readonly json: boolean;
  readonly conflicts?: ConflictResolution;
  readonly quiet?: boolean;
}

export interface LocalStateCommandOptions {
  readonly root: string;
  readonly json: boolean;
}

export interface InitCommandOptions {
  readonly root: string;
  readonly author: InitAuthor;
  readonly workspacePath: string;
  readonly authorPath?: string;
  readonly pack: readonly string[];
  readonly packSourcePath?: string;
  readonly destination: string;
  readonly dryRun: boolean;
  readonly docs?: boolean;
  readonly yes: boolean;
  readonly input: boolean;
  readonly json: boolean;
}

export interface ConfigureCommandOptions {
  readonly root: string;
  readonly defaultAction?: BuildDefaultAction;
  readonly cache?: BuildCacheMode;
  readonly dryRun: boolean;
  readonly yes: boolean;
  readonly input: boolean;
  readonly json: boolean;
}

export interface PackCommandOptions {
  readonly root: string;
  readonly json: boolean;
  readonly query?: string;
  readonly yes: boolean;
  readonly input: boolean;
  readonly dryRun: boolean;
  readonly activation?: string;
  readonly destination?: string;
  readonly sourceName?: string;
  readonly ref?: string;
}

export interface DoctorCommandOptions extends InfoCommandOptions {
  readonly root: string;
  readonly json: boolean;
  readonly input: boolean;
}

export interface UiCommandOptions extends InfoCommandOptions {
  readonly root: string;
}

export interface ServerSetupCommandOptions {
  readonly root: string;
  readonly output: string;
  readonly name: string;
  readonly url: string;
  readonly template: readonly string[];
  readonly dryRun: boolean;
  readonly yes: boolean;
  readonly input: boolean;
  readonly json: boolean;
}

export interface ServerInfoCommandOptions extends InfoCommandOptions {
  readonly root: string;
  readonly json: boolean;
}

export interface ServerDoctorCommandOptions extends ServerInfoCommandOptions {
  readonly launch: boolean;
  readonly input: boolean;
}

export interface ServerManifestCommandOptions {
  readonly root: string;
  readonly json: boolean;
}

export interface CheckCommandOptions extends CommonCommandOptions {
  readonly artifact?: "project" | "pack" | "server";
}

export interface TrustCommandOptions {
  readonly root: string;
  readonly from?: string;
  readonly yes: boolean;
  readonly input: boolean;
  readonly json: boolean;
}

export interface StatusCommandOptions extends CommonCommandOptions {
  readonly baseline?: "approved";
  readonly diff?: DiffMode;
  readonly check?: boolean;
  readonly json: boolean;
}

export interface WhyCommandOptions extends CommonCommandOptions {
  readonly verbose?: boolean;
  readonly json: boolean;
}

export interface GenerateCommandOptions extends CommonCommandOptions {
  readonly starter?: string;
  readonly dryRun: boolean;
  readonly check: boolean;
  /** false with --no-actions: skip resolved file and final actions. */
  readonly actions: boolean;
  readonly json: boolean;
  readonly quiet: boolean;
  readonly verbose: boolean;
  readonly color: boolean;
  readonly diff: DiffMode;
}

export interface DefaultCommandOptions extends InfoCommandOptions {
  readonly root: string;
  readonly input: boolean;
  readonly yes: boolean;
  readonly json: boolean;
  readonly quiet: boolean;
}

export interface WorkspaceRequestContext {
  readonly snapshot: WorkspaceSnapshot;
  readonly request: EngineRequest;
  readonly client: DryvApiClient;
  readonly session: DryvClientSession;
  readonly projectSessionId: string;
}

export interface ApiResolved {
  readonly apiResolution: ApiResolution;
}

export function collect(value: string, previous: string[]): string[] {
  return [...previous, value];
}

export function parsePositiveNumber(value: string): number {
  const number = Number(value);
  if (!Number.isFinite(number) || number <= 0) {
    throw new Error("max file size must be greater than zero");
  }
  return number;
}

export function _yesNo(value: boolean): string {
  return value ? chalk.green("yes") : chalk.dim("no");
}

export const SILENT_AUTHORING_REPORTER: AuthoringReporter = Object.freeze({
  authoring: () => {},
  authoringAccepted: () => {},
  success: () => {},
  note: () => {},
});

/** Compiler and IR details are noise here; environment changes still print. */
const BRIEF_AUTHORING_REPORTER: AuthoringReporter = Object.freeze({
  authoring: () => {},
  authoringAccepted: () => {},
  success: (message: string) => console.log(`✓ ${message}`),
  note: (message: string) => console.log(message),
});

export function machineMode(options: { readonly json?: boolean }): boolean {
  return options.json === true;
}

export function preparationOptions(options: {
  readonly yes: boolean;
  readonly input: boolean;
  readonly json?: boolean;
}): {
  readonly yes: boolean;
  readonly input: boolean;
  readonly reporter?: AuthoringReporter;
} {
  const base = {
    yes: options.yes,
    input: options.input,
  };
  return {
    ...base,
    reporter: machineMode(options)
      ? SILENT_AUTHORING_REPORTER
      : BRIEF_AUTHORING_REPORTER,
  };
}

export function commonOptions(command: Command): Command {
  return command
    .option(
      "--app <name>",
      "select application activation; repeatable",
      collect,
      [] as string[],
    )
    .option(
      "--pack <name>",
      "select pack activation; repeatable",
      collect,
      [] as string[],
    )
    .option(
      "--store <name>",
      "select logical store; repeatable",
      collect,
      [] as string[],
    )
    .option("--with-dependencies", "include provider app outputs", false)
    .option("--plain", "no animation, links or prompts", false)
    .option("--api <url>", "Dryv API base URL", getDefaultApiUrl())
    .option("--root <path>", "project root", process.cwd())
    .option("--json", "print one JSON result document to stdout", false)
    .addOption(
      new Option(
        "--max-file-size-mb <number>",
        "maximum uploaded text file size in MiB",
      )
        .default(5)
        .argParser(parsePositiveNumber),
    )
    .option(
      "--exclude <pattern>",
      "additional .gitignore-style upload exclusion; repeatable",
      collect,
      [] as string[],
    )
    .option(
      "-y, --yes",
      "approve requested environment changes without prompting",
      false,
    )
    .option(
      "--conflicts <resolution>",
      "resolve managed-file drift conflicts: block, overwrite or keep",
      parseConflictResolution,
    )
    .option("--no-input", "do not prompt; fail clearly when input is required");
}

export function resolvedCommandOptions<T extends object>(
  _options: T,
  command: Command,
): T {
  return command.optsWithGlobals() as T;
}

let activeApiExplicit = false;

/** Whether the API was named by the user (flag or environment) for the command now running. */
export function setActiveApiExplicit(value: boolean): boolean {
  activeApiExplicit = value;
  return value;
}

export async function optionsWithResolvedApi<
  T extends {
    readonly api: string;
    readonly root?: string;
    readonly apiExplicit?: boolean;
  },
>(options: T): Promise<T & ApiResolved> {
  const resolution = await resolveApiUrl(
    options.root ?? process.cwd(),
    options.api,
    getDefaultApiUrl(),
    options.apiExplicit ?? activeApiExplicit,
  );
  await ensureEngine(
    resolution.url,
    resolution.source === "explicit" ||
      (options.apiExplicit ?? activeApiExplicit),
  );
  return { ...options, api: resolution.url, apiResolution: resolution };
}

export async function apiClient(apiUrl: string): Promise<DryvApiClient> {
  // Commands that reach the Engine without resolving options first (context, info) still get the
  // temporary local Engine when nothing answers at the default URL.
  await ensureEngine(apiUrl, activeApiExplicit);
  return new DryvApiClient(apiUrl);
}

export async function previousGenerationEvidence(
  root: string,
): Promise<GenerationEvidence | null> {
  try {
    return (await readLastAppliedReceipt(root)).evidence?.evidence ?? null;
  } catch {
    return null;
  }
}

export async function receiptArtifactDigests(
  root: string,
): Promise<Map<string, string>> {
  try {
    const receipt = await readLastAppliedReceipt(root);
    return new Map(
      receipt.artifacts.map((artifact) => [
        artifact.path,
        artifact.appliedDigest,
      ]),
    );
  } catch {
    return new Map();
  }
}

export function generationConflicts(
  facts: readonly DriftFact[],
): readonly DriftFact[] {
  return facts.filter(
    (fact) =>
      fact.ownership === "managed" &&
      fact.classification === "manual-drift-and-generation-change",
  );
}

export function conflictSummary(conflicts: readonly DriftFact[]): string {
  const paths = conflicts.map((conflict) => `  ${conflict.path}`).join("\n");
  return `Manual edits conflict with changed definitions in ${conflicts.length} managed file${conflicts.length === 1 ? "" : "s"}:\n${paths}\nChoose an explicit resolution with --conflicts overwrite or --conflicts keep; use --conflicts block to leave every file unchanged.`;
}

export async function selectConflictResolution(
  options: CommonCommandOptions,
  conflicts: readonly DriftFact[],
): Promise<ConflictResolution> {
  if (options.conflicts !== undefined) return options.conflicts;
  if (conflicts.length === 0) return "block";
  const interaction = defaultInteractionPolicy(options);
  if (!interaction.canPrompt) return "block";
  return selectPrompt(
    `Resolve ${conflicts.length} managed-file conflict${conflicts.length === 1 ? "" : "s"}?`,
    [
      {
        value: "overwrite",
        label: "Overwrite with generated output",
        description: "Discard manual edits in the conflicting managed files.",
      },
      {
        value: "keep",
        label: "Keep manual edits",
        description:
          "Skip conflicting files and apply other generated changes.",
      },
      {
        value: "block",
        label: "Cancel apply",
        description: "Leave every generated file unchanged.",
      },
    ],
    interaction,
  );
}

export function parseDiffMode(value: string): DiffMode {
  if (value !== "stat" && value !== "names" && value !== "full") {
    throw new Error("--diff must be stat, names, or full");
  }
  return value;
}

export function parseAuthor(value: string): InitAuthor {
  if (value === "ir" || value === "typescript" || value === "python")
    return value;
  throw new Error("--author must be ir, typescript, or python");
}

export function parseDefaultAction(value: string): BuildDefaultAction {
  if (value === "plan" || value === "generate") return value;
  throw new Error("--default-action must be plan or generate");
}

export function parseRuntimeIrFormat(value: string): RuntimeIrFormat {
  if (value === "yaml" || value === "json" || value === "jsonl") return value;
  throw new Error("--ir-format must be yaml, json, or jsonl");
}

export function parseCacheMode(value: string): BuildCacheMode {
  if (value === "reuse" || value === "refresh" || value === "disabled")
    return value;
  throw new Error("--cache must be reuse, refresh, or disabled");
}

export function parseConflictResolution(value: string): ConflictResolution {
  if (value === "block" || value === "overwrite" || value === "keep")
    return value;
  throw new Error("--conflicts must be block, overwrite, or keep");
}

export async function createWorkspaceRequest(
  options: CommonCommandOptions,
  materializePacks = false,
  reporter?: GenerationReporter,
): Promise<WorkspaceRequestContext> {
  const snapshot = withBuildSelection(
    await loadDryvWorkspace(options.root, {
      maxFileBytes: Math.round(options.maxFileSizeMb * 1024 * 1024),
      extraIgnores: options.exclude,
    }),
    {
      apps: options.app ?? [],
      packs: options.pack ?? [],
      stores: options.store ?? [],
      with_dependencies: options.withDependencies ?? false,
    },
  );
  if (reporter !== undefined) reporter.workspace(snapshot);
  else if (!machineMode(options)) printWorkspaceSummary(snapshot);

  const materialized = materializePacks
    ? await materializeUsagePacks(snapshot)
    : null;
  if (materialized !== null) {
    for (const pack of materialized.packs) {
      if (reporter !== undefined) {
        reporter.pack(
          pack.pack,
          pack.sourceType,
          pack.path,
          pack.contentDigest,
        );
      }
    }
  }

  const connected = await connectProjectSession(options.api, snapshot.root, {});
  try {
    return {
      snapshot,
      request: new EngineRequest(
        `dryv-cli-${randomUUID()}`,
        materialized?.files ?? snapshot.files,
        new JsonObject(),
      ),
      client: connected.client,
      session: connected.session,
      projectSessionId: connected.projectSessionId,
    };
  } catch (error: unknown) {
    await connected.session.close();
    throw error;
  }
}

export async function discardBuild(
  client: DryvApiClient,
  build: AuthoringBuildReference | null,
): Promise<void> {
  if (build === null) return;
  try {
    await client.discardAuthoring(build.sessionId, build.buildId);
  } catch {
    // Build-specific operations consume the Runtime IR atomically before invoking the Engine.
  }
}

export async function closeProjectConnection(
  client: DryvApiClient,
  session: DryvClientSession,
  build: AuthoringBuildReference | null,
  sourceBuilds: readonly SourceAuthoringBuild[] = [],
): Promise<void> {
  for (const entry of sourceBuilds) await discardBuild(client, entry.build);
  await discardBuild(client, build);
  client.clearActivity();
  await session.close();
}

export function sourceBuildRefs(
  sourceBuilds: readonly SourceAuthoringBuild[],
): readonly AuthoredSourceBuildRef[] {
  return sourceBuilds.map((entry) => ({
    source: entry.source,
    buildId: entry.build.buildId,
  }));
}
