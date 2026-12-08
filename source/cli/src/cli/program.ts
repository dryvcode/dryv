import { randomUUID } from "node:crypto";
import { mkdir, stat } from "node:fs/promises";
import path from "node:path";
import chalk from "chalk";
import { Command, Option } from "commander";
import { safeToolingPath, workspacePath } from "#root/shared/project-config.js";
import {
  type AuthoredSourceBuildRef,
  type AuthoringBuildReference,
  DryvApiClient,
} from "#root/src/api/client.js";
import {
  activitySummary,
  connectProjectSession,
} from "#root/src/api/project-session.js";
import type { DryvClientSession } from "#root/src/api/session.js";
import {
  type AuthoringReporter,
  prepareRuntimeForOperation,
  type SourceAuthoringBuild,
} from "#root/src/authoring/build.js";
import {
  downloadRuntimeIr,
  type RuntimeIrFormat,
  runtimeIrOutputFromUsage,
  validateRuntimeIrOutputs,
  writeRuntimeIrBuild,
} from "#root/src/authoring/ir-output.js";
import { composeWorkflowCapabilities } from "#root/src/capabilities/workflows.js";
import {
  type ChangeAnalysis,
  GenerationCompleted,
  GenerationDiagnostic,
  type GenerationEvidence,
  GenerationStarted,
  type ResolvedAction,
} from "#root/src/contracts/api.js";
import type { ContextFieldInfo } from "#root/src/contracts/context.js";
import {
  EngineRequest,
  GeneratedArtifact,
} from "#root/src/contracts/foundation.js";
import { JsonObject } from "#root/src/contracts/json.js";
import {
  type ActivityEvent,
  ActivityStreamRef,
} from "#root/src/contracts/session.js";
import { validateLocalPack } from "#root/src/developer/packs.js";
import { developerDiagnostics } from "#root/src/diagnostics/developer.js";
import { ensureEngine } from "#root/src/engine/throwaway.js";
import { findGuide, GUIDES } from "#root/src/guides/guides.js";
import { writeProjectDocs } from "#root/src/guides/project-docs.js";
import {
  catalogEntry,
  loadPackCatalog,
  type PackCatalogEntry,
  searchPackCatalog,
} from "#root/src/resources/catalog.js";
import { materializeUsagePacks } from "#root/src/resources/materialize.js";
import { CLI_VERSION } from "#root/src/version.js";
import {
  ACTION_PRESETS,
  planActionAdd,
} from "#root/src/workspace/action-presets.js";
import {
  applyFileActions,
  runFinalActions,
} from "#root/src/workspace/actions.js";
import {
  type ArtifactChange,
  applyArtifactChanges,
  type ConflictResolution,
  CurrentContentPrefetch,
  GenerationCollector,
  inspectArtifactChanges,
} from "#root/src/workspace/artifacts.js";
import {
  encodeCheckpointEvidence,
  evidencePackNames,
} from "#root/src/workspace/checkpoint-evidence.js";
import { explainApprovedChanges } from "#root/src/workspace/checkpoint-explain.js";
import {
  checkpointCommand,
  invalidateSuccessfulGeneration,
  irSourcePaths,
  primaryAuthoringSource,
  recordSuccessfulGeneration,
  sourceNamesForPacks,
} from "#root/src/workspace/checkpoint-generation.js";
import {
  applyConfigChange,
  type BuildCacheMode,
  type BuildDefaultAction,
  type InitAuthor,
  type PackSelection,
  parsePackSelection,
  planConfigure,
  planInit,
  planPackAdd,
  planPackRemove,
  planPackUpdate,
} from "#root/src/workspace/configure.js";
import {
  buildDoctorReport,
  type DoctorIssue,
} from "#root/src/workspace/doctor.js";
import {
  buildDriftFacts,
  currentDigest,
  type DriftFact,
  type DriftKind,
} from "#root/src/workspace/drift.js";
import { explainArtifact, explainChange } from "#root/src/workspace/explain.js";
import {
  loadDryvWorkspace,
  type WorkspaceSnapshot,
} from "#root/src/workspace/loader.js";
import { withBuildSelection } from "#root/src/workspace/selection.js";
import {
  type ApiResolution,
  defaultServerManifestPath,
  parseTemplateServerEndpoint,
  planServerSetup,
  resolveApiUrl,
  type ServerDiagnostic,
  validateServerManifest,
} from "#root/src/workspace/server.js";
import { staleDeleteArtifacts } from "#root/src/workspace/stale.js";
import {
  buildApplyJournal,
  buildEvidenceSnapshot,
  buildLastAppliedReceipt,
  buildSavedPlanBundle,
  prepareRunLog,
  readApplyJournal,
  readJournalBlob,
  readLastAppliedReceipt,
  readSavedPlanBlob,
  readSavedPlanBundle,
  writeApplyJournal,
  writeLastAppliedReceipt,
  writeSavedPlanBundle,
} from "#root/src/workspace/state.js";
import { cleanStorage } from "#root/src/workspace/storage.js";
import { doctorTemplateServerRuntime } from "#root/src/workspace/template-server.js";
import {
  revokeWorkspaceTrust,
  trustRequiredResult,
  trustWorkspace,
  type WorkspaceTrustStatus,
  workspaceTrustStatus,
} from "#root/src/workspace/trust.js";
import { getDefaultApiUrl } from "./defaults.ts";
import { registerDeveloperArtifactCommands } from "./developer-artifacts.ts";
import {
  confirmPrompt,
  defaultInteractionPolicy,
  PromptCancelled,
  secretInputPrompt,
  selectPrompt,
} from "./interaction.ts";
import { CLI_DIAGNOSTIC, printMachineResult } from "./machine.ts";
import {
  printDeveloperDiagnostics,
  printDiagnostic,
  printDiagnostics,
  printSuccess,
  printWorkspaceSummary,
} from "./output.ts";
import { parityOperation } from "./parity.ts";
import {
  type DiffMode,
  GenerationReporter,
  liveArtifactProgress,
  type OutputMode,
  reportedConflicts,
} from "./reporting/generation.ts";
import { ensureWorkspaceTrust } from "./trust-gate.ts";
import {
  runTerminalUi,
  type TerminalUiAction,
  type TerminalUiSummary,
} from "./ui.ts";

interface InfoCommandOptions {
  readonly api: string;
  readonly root?: string;
  readonly json?: boolean;
}

interface BuildCommandOptions extends InfoCommandOptions {
  readonly root: string;
  readonly yes: boolean;
  readonly input: boolean;
  readonly json: boolean;
  readonly irOut?: string;
  readonly irName?: string;
  readonly irFormat: readonly RuntimeIrFormat[];
}

interface WatchCommandOptions extends InfoCommandOptions {
  readonly root: string;
  readonly system: boolean;
  readonly fromNow: boolean;
}

interface CommonCommandOptions extends InfoCommandOptions {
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

interface LocalStateCommandOptions {
  readonly root: string;
  readonly json: boolean;
}

interface InitCommandOptions {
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

interface ConfigureCommandOptions {
  readonly root: string;
  readonly defaultAction?: BuildDefaultAction;
  readonly cache?: BuildCacheMode;
  readonly dryRun: boolean;
  readonly yes: boolean;
  readonly input: boolean;
  readonly json: boolean;
}

interface PackCommandOptions {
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

interface DoctorCommandOptions extends InfoCommandOptions {
  readonly root: string;
  readonly json: boolean;
  readonly input: boolean;
}

interface UiCommandOptions extends InfoCommandOptions {
  readonly root: string;
}

interface ServerSetupCommandOptions {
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

interface ServerInfoCommandOptions extends InfoCommandOptions {
  readonly root: string;
  readonly json: boolean;
}

interface ServerDoctorCommandOptions extends ServerInfoCommandOptions {
  readonly launch: boolean;
  readonly input: boolean;
}

interface ServerManifestCommandOptions {
  readonly root: string;
  readonly json: boolean;
}

interface CheckCommandOptions extends CommonCommandOptions {
  readonly artifact?: "project" | "pack" | "server";
}

interface TrustCommandOptions {
  readonly root: string;
  readonly yes: boolean;
  readonly input: boolean;
  readonly json: boolean;
}

interface StatusCommandOptions extends CommonCommandOptions {
  readonly baseline?: "approved";
  readonly diff?: DiffMode;
  readonly check?: boolean;
  readonly json: boolean;
}

interface WhyCommandOptions extends CommonCommandOptions {
  readonly json: boolean;
}

interface GenerateCommandOptions extends CommonCommandOptions {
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

interface DefaultCommandOptions extends InfoCommandOptions {
  readonly root: string;
  readonly input: boolean;
  readonly yes: boolean;
  readonly json: boolean;
  readonly quiet: boolean;
}

interface WorkspaceRequestContext {
  readonly snapshot: WorkspaceSnapshot;
  readonly request: EngineRequest;
  readonly client: DryvApiClient;
  readonly session: DryvClientSession;
  readonly projectSessionId: string;
}

interface ApiResolved {
  readonly apiResolution: ApiResolution;
}

function collect(value: string, previous: string[]): string[] {
  return [...previous, value];
}

function parsePositiveNumber(value: string): number {
  const number = Number(value);
  if (!Number.isFinite(number) || number <= 0) {
    throw new Error("max file size must be greater than zero");
  }
  return number;
}

function _yesNo(value: boolean): string {
  return value ? chalk.green("yes") : chalk.dim("no");
}

const SILENT_AUTHORING_REPORTER: AuthoringReporter = Object.freeze({
  authoring: () => {},
  authoringAccepted: () => {},
  success: () => {},
  note: () => {},
});

function machineMode(options: { readonly json?: boolean }): boolean {
  return options.json === true;
}

function preparationOptions(options: {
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
  return machineMode(options)
    ? { ...base, reporter: SILENT_AUTHORING_REPORTER }
    : base;
}

function commonOptions(command: Command): Command {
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

function resolvedCommandOptions<T extends object>(
  _options: T,
  command: Command,
): T {
  return command.optsWithGlobals() as T;
}

let activeApiExplicit = false;

async function optionsWithResolvedApi<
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

async function previousGenerationEvidence(
  root: string,
): Promise<GenerationEvidence | null> {
  try {
    return (await readLastAppliedReceipt(root)).evidence?.evidence ?? null;
  } catch {
    return null;
  }
}

async function receiptArtifactDigests(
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

function generationConflicts(
  facts: readonly DriftFact[],
): readonly DriftFact[] {
  return facts.filter(
    (fact) =>
      fact.ownership === "managed" &&
      fact.classification === "manual-drift-and-generation-change",
  );
}

function conflictSummary(conflicts: readonly DriftFact[]): string {
  const paths = conflicts.map((conflict) => `  ${conflict.path}`).join("\n");
  return `Manual edits conflict with changed definitions in ${conflicts.length} managed file${conflicts.length === 1 ? "" : "s"}:\n${paths}\nChoose an explicit resolution with --conflicts overwrite or --conflicts keep; use --conflicts block to leave every file unchanged.`;
}

async function selectConflictResolution(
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

function parseDiffMode(value: string): DiffMode {
  if (value !== "stat" && value !== "names" && value !== "full") {
    throw new Error("--diff must be stat, names, or full");
  }
  return value;
}

function parseAuthor(value: string): InitAuthor {
  if (value === "ir" || value === "typescript" || value === "python")
    return value;
  throw new Error("--author must be ir, typescript, or python");
}

function parseDefaultAction(value: string): BuildDefaultAction {
  if (value === "plan" || value === "generate") return value;
  throw new Error("--default-action must be plan or generate");
}

function parseRuntimeIrFormat(value: string): RuntimeIrFormat {
  if (value === "yaml" || value === "json" || value === "jsonl") return value;
  throw new Error("--ir-format must be yaml, json, or jsonl");
}

function parseCacheMode(value: string): BuildCacheMode {
  if (value === "reuse" || value === "refresh" || value === "disabled")
    return value;
  throw new Error("--cache must be reuse, refresh, or disabled");
}

function parseConflictResolution(value: string): ConflictResolution {
  if (value === "block" || value === "overwrite" || value === "keep")
    return value;
  throw new Error("--conflicts must be block, overwrite, or keep");
}

async function createWorkspaceRequest(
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
      } else if (!machineMode(options)) {
        console.log(
          chalk.dim(
            `pack ${pack.pack}  ${pack.sourceType} → ${pack.path}  ${pack.contentDigest.slice(0, 20)}…`,
          ),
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

async function discardBuild(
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

async function closeProjectConnection(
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

function sourceBuildRefs(
  sourceBuilds: readonly SourceAuthoringBuild[],
): readonly AuthoredSourceBuildRef[] {
  return sourceBuilds.map((entry) => ({
    source: entry.source,
    buildId: entry.build.buildId,
  }));
}

async function runDefaultCommand(
  program: Command,
  options: DefaultCommandOptions,
): Promise<void> {
  const policy = defaultInteractionPolicy(options);
  if (!policy.canPrompt) {
    if (options.json) {
      printMachineResult(
        "default",
        "input-required",
        {
          message:
            "run dryv --help or provide a subcommand in non-interactive mode",
        },
        CLI_DIAGNOSTIC.inputRequired,
      );
      process.exitCode = 2;
      return;
    }
    console.error(
      "DRYV_INPUT_REQUIRED: run dryv --help or provide a subcommand in non-interactive mode",
    );
    process.exitCode = 2;
    return;
  }

  console.log(chalk.bold("Dryv"));
  console.log(chalk.dim(`  workspace ${options.root}`));
  try {
    const snapshot = await loadDryvWorkspace(options.root);
    console.log(
      `  project   ${chalk.green("detected")} (${snapshot.files.length} bootstrap file${snapshot.files.length === 1 ? "" : "s"})`,
    );
  } catch (error: unknown) {
    const message = error instanceof Error ? error.message : String(error);
    console.log(
      `  project   ${chalk.yellow("not ready")} ${chalk.dim(message)}`,
    );
  }
  type DefaultAction =
    | "info"
    | "validate"
    | "plan"
    | "status"
    | "dry-run"
    | "help"
    | "cancel";
  let action: DefaultAction;
  try {
    action = await selectPrompt<DefaultAction>(
      "\nChoose an action",
      [
        {
          value: "status",
          label: "Status",
          description: "show generated output drift",
        },
        {
          value: "dry-run",
          label: "Generate dry run",
          description: "preview generated changes without writing files",
        },
        {
          value: "plan",
          label: "Plan",
          description: "save a rendered plan for later apply",
        },
        {
          value: "validate",
          label: "Validate",
          description: "check Dryv inputs",
        },
        {
          value: "info",
          label: "Info",
          description: "show the connected API and renderers",
        },
        { value: "help", label: "Help", description: "print all CLI commands" },
        { value: "cancel", label: "Cancel" },
      ],
      policy,
    );
  } catch (error: unknown) {
    if (error instanceof PromptCancelled) {
      console.log(chalk.dim("No files were changed."));
      process.exitCode = 130;
      return;
    }
    throw error;
  }
  const common = {
    api: options.api,
    root: options.root,
    maxFileSizeMb: 5,
    exclude: [] as string[],
    yes: options.yes,
    input: options.input,
    json: false,
  };
  if (action === "status") await runStatus({ ...common, json: false });
  else if (action === "dry-run")
    await runGenerate({
      ...common,
      dryRun: true,
      check: false,
      actions: true,
      json: false,
      quiet: false,
      verbose: false,
      color: true,
      diff: "stat",
    });
  else if (action === "plan") await runPlan(common);
  else if (action === "validate") await runValidate(common);
  else if (action === "info")
    await runInfo({ api: options.api, root: options.root });
  else if (action === "help") console.log(program.helpInformation());
  else {
    console.log(chalk.dim("No files were changed."));
    process.exitCode = 130;
  }
}

async function terminalUiSummary(root: string): Promise<TerminalUiSummary> {
  let project: "ready" | "not-ready" = "not-ready";
  try {
    await loadDryvWorkspace(root);
    project = "ready";
  } catch {
    project = "not-ready";
  }

  const trust = await workspaceTrustStatus(root);
  let pending: number | undefined;
  let drift: number | undefined;
  try {
    const receipt = await readLastAppliedReceipt(root);
    pending = receipt.artifacts.length;
    let changed = 0;
    for (const artifact of receipt.artifacts) {
      if ((await currentDigest(root, artifact.path)) !== artifact.appliedDigest)
        changed += 1;
    }
    drift = changed;
  } catch {
    pending = undefined;
    drift = undefined;
  }

  return Object.freeze({
    workspace: trust.canonicalPath,
    project,
    trusted: trust.trusted,
    ...(pending === undefined ? {} : { pending }),
    ...(drift === undefined ? {} : { drift }),
  });
}

async function runUiAction(run: () => Promise<void>): Promise<void> {
  const previous = process.exitCode;
  process.exitCode = undefined;
  try {
    await run();
    if (process.exitCode !== undefined && process.exitCode !== 0) {
      console.log(chalk.dim(`dryv action exit ${process.exitCode}`));
    }
  } finally {
    process.exitCode = previous;
  }
}

async function runUi(options: UiCommandOptions): Promise<void> {
  const common = {
    api: options.api,
    root: options.root,
    maxFileSizeMb: 5,
    exclude: [] as string[],
    yes: false,
    input: true,
    json: false,
  };

  const actions: readonly TerminalUiAction[] = [
    {
      id: parityOperation("status").operation,
      label: "Status",
      description: "Inspect generated output drift and freshness.",
      shortcut: "s",
      run: async () =>
        runUiAction(async () => runStatus({ ...common, json: false })),
    },
    {
      id: parityOperation("validate").operation,
      label: "Validate",
      description: "Prepare and validate the current Dryv project.",
      shortcut: "v",
      run: async () => runUiAction(async () => runValidate(common)),
    },
    {
      id: parityOperation("plan").operation,
      label: "Plan",
      description:
        "Render and save a generation plan without changing project files.",
      shortcut: "p",
      run: async () => runUiAction(async () => runPlan(common)),
    },
    {
      id: parityOperation("generate.preview").operation,
      label: "Generate preview",
      description: "Run generation in dry-run mode and review bounded changes.",
      shortcut: "g",
      run: async () =>
        runUiAction(async () =>
          runGenerate({
            ...common,
            dryRun: true,
            check: false,
            actions: true,
            json: false,
            quiet: false,
            verbose: false,
            color: process.env.NO_COLOR === undefined,
            diff: "stat",
          }),
        ),
    },
    {
      id: parityOperation("doctor").operation,
      label: "Doctor",
      description:
        "Inspect project, environment, API, renderers and remediation facts.",
      shortcut: "d",
      run: async () =>
        runUiAction(async () =>
          runDoctor({
            api: options.api,
            root: options.root,
            json: false,
            input: true,
          }),
        ),
    },
    {
      id: parityOperation("pack.search").operation,
      label: "Packs",
      description: "Browse the current official pack catalog projection.",
      shortcut: "a",
      run: async () =>
        runUiAction(async () =>
          runPackSearch(undefined, {
            root: options.root,
            json: false,
            yes: false,
            input: true,
            dryRun: true,
          }),
        ),
    },
    {
      id: parityOperation("server.info").operation,
      label: "Server info",
      description: "Inspect the connected API, Engine and Template Servers.",
      shortcut: "i",
      run: async () =>
        runUiAction(async () =>
          runServerInfo({
            api: options.api,
            root: options.root,
            json: false,
          }),
        ),
    },
  ];

  await runTerminalUi({
    actions,
    summary: async () => terminalUiSummary(options.root),
  });
}

interface ContextCommandOptions {
  readonly api: string;
  readonly json: boolean;
}

function describeField(field: ContextFieldInfo): string {
  const shape =
    field.cardinality === "collection" ? `${field.name}[]` : field.name;
  const targets =
    field.targets.length > 0 ? ` → ${field.targets.join(" | ")}` : "";
  return `${shape}${targets} ${chalk.dim(`(${field.cardinality}, ${field.source}/${field.provider})`)}`;
}

async function runContextList(options: ContextCommandOptions): Promise<void> {
  const catalog = await (await apiClient(options.api)).contextCatalog();
  if (options.json) {
    printMachineResult("context.list", "ok", { catalog });
    return;
  }
  console.log(chalk.bold(`Context roots (${catalog.version})`));
  for (const root of catalog.roots) {
    const path = root.collection ? `${root.path}[]` : root.path;
    console.log(
      `  ${path.padEnd(28)} ${root.contextType} ${chalk.dim(root.availability.join(", "))}`,
    );
  }
  console.log(chalk.bold(`\nContext types (${catalog.types.length})`));
  for (const type of catalog.types) {
    console.log(
      `  ${type.key} ${chalk.dim(type.fields.map((field) => field.name).join(", "))}`,
    );
  }
  console.log(
    chalk.dim(
      "\nShow one path: dryv context show schema.fields[].value.is.boolean",
    ),
  );
}

async function runContextShow(
  path: string,
  options: ContextCommandOptions,
): Promise<void> {
  const client = await apiClient(options.api);
  const result = await client.contextPath(path);
  if (options.json) {
    printMachineResult(
      "context.show",
      result.error === null ? "ok" : "error",
      { path, result },
      result.error?.code ?? null,
    );
    if (result.error !== null) process.exitCode = 1;
    return;
  }
  if (result.error !== null) {
    console.log(chalk.red(`${result.error.code}: ${result.error.message}`));
    process.exitCode = 1;
    return;
  }
  const info = result.info;
  if (!info)
    throw new TypeError("explain result is missing artifact information");
  console.log(chalk.bold(info.path));
  console.log(
    `  root:  ${info.root.path} (${info.root.kind}, ${info.root.contextType})`,
  );
  if (info.namedMapKey) {
    console.log(
      "  a key the pack declares (pack inputs or file symbols); its value is a scalar",
    );
    return;
  }
  if (info.field !== null) console.log(`  field: ${describeField(info.field)}`);
  if (info.targets.length > 0) {
    const catalog = await client.contextCatalog();
    for (const key of info.targets) {
      const type = catalog.types.find((item) => item.key === key);
      if (type === undefined) continue;
      console.log(chalk.bold(`\n  ${key}`));
      for (const field of type.fields)
        console.log(`    ${describeField(field)}`);
    }
  }
}

async function runInfo(options: InfoCommandOptions): Promise<void> {
  const resolved = await optionsWithResolvedApi(options);
  options = resolved;
  const info = await (await apiClient(options.api)).info();
  if (options.json === true) {
    printMachineResult("info", "ok", {
      info,
      apiResolution: resolved.apiResolution,
    });
    return;
  }
  console.log(chalk.bold(`${info.name} ${info.version}`));
  console.log(`API:    ${info.url ?? options.api}`);
  console.log(
    `API source: ${resolved.apiResolution.source}${resolved.apiResolution.manifestPath === undefined ? "" : ` (${resolved.apiResolution.manifestPath})`}`,
  );
  console.log(`Engine: ${info.engine.engineVersion}`);
  console.log(`Workflows: ${info.engine.workflows.join(", ") || "none"}`);
  console.log(
    `Authoring protocol: ${info.engine.authoringProtocolVersions.join(", ") || "none"}`,
  );
  console.log(
    `Runtime IR: ${info.engine.runtimeIRVersions.join(", ") || "none"}`,
  );

  if (info.clientSession !== null) {
    console.log(chalk.bold("\nClient sessions"));
    console.log(`  WebSocket: ${info.clientSession.websocketUrl}`);
    console.log(
      `  Heartbeat: every ${info.clientSession.heartbeatIntervalSeconds}s · timeout ${info.clientSession.heartbeatTimeoutSeconds}s`,
    );
    console.log(`  Streams:   ${info.clientSession.streams.join(", ")}`);
  }

  console.log(
    chalk.bold(`\nTemplate servers (${info.templateServers.length})`),
  );
  if (info.templateServers.length === 0) {
    console.log(chalk.dim("  none connected"));
  } else {
    for (const server of info.templateServers) {
      const state = server.ready ? chalk.green("●") : chalk.yellow("○");
      console.log(
        `  ${state} ${chalk.bold(server.name)} ${chalk.dim(server.version)}`,
      );
      console.log(chalk.dim(`      HTTP ${server.url}`));
      console.log(chalk.dim(`      WS   ${server.websocketUrl}`));
    }
  }
}

async function runBuild(options: BuildCommandOptions): Promise<void> {
  const resolved = await optionsWithResolvedApi(options);
  options = resolved;
  if (
    !(await ensureTrustedForCommand(options.root, {
      json: options.json,
      input: options.input,
    }))
  )
    return;
  const snapshot = await loadDryvWorkspace(options.root);
  const connected = await connectProjectSession(options.api, snapshot.root, {});
  let build: AuthoringBuildReference | null = null;
  let sourceBuilds: readonly SourceAuthoringBuild[] = [];
  try {
    const prepared = await prepareRuntimeForOperation(
      connected.client,
      snapshot,
      preparationOptions(options),
    );
    build = prepared.build;
    sourceBuilds = prepared.sourceBuilds;
    if (build === null) {
      throw new Error(
        "Dryv source is already canonical Runtime IR; build requires authored source.",
      );
    }
    const output = await runtimeIrOutputFromUsage(
      snapshot.root,
      {
        ...(options.irOut === undefined ? {} : { out: options.irOut }),
        ...(options.irName === undefined ? {} : { name: options.irName }),
        formats: options.irFormat,
      },
      build.source,
    );
    const exports = [{ build, output }];
    for (const entry of sourceBuilds) {
      exports.push({
        build: entry.build,
        output: await runtimeIrOutputFromUsage(snapshot.root, {}, entry.source),
      });
    }
    await validateRuntimeIrOutputs(
      snapshot.root,
      exports.map((entry) => entry.output),
    );
    const files = [];
    for (const entry of exports) {
      files.push(
        ...(await writeRuntimeIrBuild(
          options.api,
          snapshot.root,
          entry.build.sessionId,
          entry.build.buildId,
          entry.output,
        )),
      );
    }
    if (options.json) {
      printMachineResult("build", "completed", {
        files,
        apiResolution: resolved.apiResolution,
      });
    } else {
      for (const file of files)
        console.log(`${chalk.green("✓")} ${file.format} ${file.path}`);
      console.log(chalk.green("✓ Built Runtime IR."));
    }
  } finally {
    await closeProjectConnection(
      connected.client,
      connected.session,
      build,
      sourceBuilds,
    );
  }
  if (options.json) {
    return;
  }
}

function printConfigPreview(
  title: string,
  pathValue: string,
  content: string,
): void {
  console.log(chalk.bold(title));
  console.log(chalk.dim(`  ${pathValue}`));
  console.log("");
  console.log(content.trimEnd());
}

async function approveConfigChange(
  question: string,
  options: {
    readonly yes: boolean;
    readonly input: boolean;
    readonly json: boolean;
  },
): Promise<boolean> {
  if (options.yes) return true;
  const policy = defaultInteractionPolicy({
    input: options.input,
    yes: options.yes,
    json: options.json,
    quiet: false,
  });
  if (!policy.canPrompt) return false;
  try {
    return await confirmPrompt(question, policy);
  } catch (error: unknown) {
    if (error instanceof PromptCancelled) {
      process.exitCode = 130;
      return false;
    }
    throw error;
  }
}

async function runInit(options: InitCommandOptions): Promise<void> {
  const packs: PackSelection[] = options.pack.map(parsePackSelection);
  const workingPath = workspacePath(options.workspacePath);
  safeToolingPath(options.root, workingPath);
  const change = await planInit({
    root: options.root,
    author: options.author,
    workspacePath: workingPath,
    authorPath:
      options.authorPath ??
      `${workingPath}/contracts/${options.author === "typescript" ? "index.ts" : options.author === "python" ? "main.py" : "dryv.ir.yaml"}`,
    packSourcePath: options.packSourcePath ?? `${workingPath}/packs`,
    destination: options.destination,
    packs,
  });
  if (change.exists) {
    const message = "dryv.yaml already exists; use dryv configure";
    if (options.json) {
      printMachineResult("init", "exists", { path: change.path, message });
    } else {
      console.error(chalk.yellow(message));
    }
    process.exitCode = 3;
    return;
  }

  if (options.dryRun) {
    if (options.json) {
      printMachineResult("init", "preview", {
        path: change.path,
        content: change.content,
      });
    } else {
      printConfigPreview("Dryv init preview", change.path, change.content);
    }
    return;
  }

  if (!options.json)
    printConfigPreview("Dryv init will write", change.path, change.content);
  if (!(await approveConfigChange("Write dryv.yaml?", options))) {
    if (options.json) {
      printMachineResult(
        "init",
        "input-required",
        {
          path: change.path,
          message: "use --yes to write dryv.yaml non-interactively",
        },
        CLI_DIAGNOSTIC.inputRequired,
      );
    } else {
      console.error(
        chalk.yellow(
          "DRYV_INPUT_REQUIRED: use --yes to write dryv.yaml non-interactively",
        ),
      );
    }
    process.exitCode = process.exitCode === 130 ? 130 : 2;
    return;
  }

  await applyConfigChange(change);
  for (const directory of ["contracts", "packs", "ir"])
    await mkdir(safeToolingPath(options.root, `${workingPath}/${directory}`), {
      recursive: true,
    });
  const docs =
    options.docs === false ? undefined : await writeProjectDocs(options.root);
  if (options.json) {
    printMachineResult("init", "applied", {
      path: change.path,
      docs: docs?.written ?? [],
    });
  } else {
    console.log(chalk.green(`✓ Wrote ${change.path}`));
    for (const file of docs?.written ?? [])
      console.log(chalk.green(`✓ Wrote ${file}`));
    console.log(
      chalk.dim(
        "Next: dryv docs  (built-in guides) · dryv validate · dryv plan",
      ),
    );
  }
}

async function runConfigure(options: ConfigureCommandOptions): Promise<void> {
  if (options.defaultAction === undefined && options.cache === undefined) {
    const message = "provide --default-action and/or --cache";
    if (options.json) {
      printMachineResult(
        "configure",
        "input-required",
        { message },
        CLI_DIAGNOSTIC.inputRequired,
      );
    } else {
      console.error(chalk.yellow(message));
    }
    process.exitCode = 2;
    return;
  }

  const change = await planConfigure(
    Object.assign(
      { root: options.root },
      options.defaultAction === undefined
        ? {}
        : { defaultAction: options.defaultAction },
      options.cache === undefined ? {} : { cache: options.cache },
    ),
  );

  if (options.dryRun) {
    if (options.json) {
      printMachineResult("configure", "preview", {
        path: change.path,
        content: change.content,
      });
    } else {
      printConfigPreview("Dryv configure preview", change.path, change.content);
    }
    return;
  }

  if (!options.json)
    printConfigPreview(
      "Dryv configure will write",
      change.path,
      change.content,
    );
  if (!(await approveConfigChange("Write dryv.yaml changes?", options))) {
    if (options.json) {
      printMachineResult(
        "configure",
        "input-required",
        {
          path: change.path,
          message: "use --yes to write dryv.yaml changes non-interactively",
        },
        CLI_DIAGNOSTIC.inputRequired,
      );
    } else {
      console.error(
        chalk.yellow(
          "DRYV_INPUT_REQUIRED: use --yes to write dryv.yaml non-interactively",
        ),
      );
    }
    process.exitCode = process.exitCode === 130 ? 130 : 2;
    return;
  }

  await applyConfigChange(change, true);
  if (options.json) {
    printMachineResult("configure", "applied", { path: change.path });
  } else {
    console.log(chalk.green(`✓ Updated ${change.path}`));
  }
}

function printPackEntry(entry: PackCatalogEntry): void {
  console.log(`${chalk.bold(entry.id)} ${chalk.dim(entry.version)}`);
  console.log(`  ${entry.title}`);
  if (entry.summary !== "") console.log(`  ${chalk.dim(entry.summary)}`);
  const tags = [...entry.languages, ...entry.frameworks, ...entry.tags];
  if (tags.length > 0) console.log(`  ${chalk.dim(tags.join(", "))}`);
}

let _activeApiUrl = getDefaultApiUrl();

/** The pack catalogue comes from a packs checkout; see resources/catalog.ts for how it is located. */
async function loadCatalog(
  projectRoot: string = process.cwd(),
): Promise<readonly PackCatalogEntry[]> {
  return await loadPackCatalog(undefined, projectRoot);
}

async function catalogForCommand(
  query = "",
  projectRoot?: string,
): Promise<readonly PackCatalogEntry[]> {
  return searchPackCatalog(await loadCatalog(projectRoot), query);
}

async function runPackSearch(
  query: string | undefined,
  options: PackCommandOptions,
): Promise<void> {
  const entries = await catalogForCommand(query ?? "", options.root);
  if (options.json) {
    printMachineResult("pack.search", "ok", { entries });
    return;
  }
  if (entries.length === 0) {
    console.log(chalk.yellow("No packs found."));
    return;
  }
  for (const entry of entries) printPackEntry(entry);
}

async function runPackInfo(
  id: string,
  options: PackCommandOptions,
): Promise<void> {
  const entry = catalogEntry(await loadCatalog(options.root), id);
  if (options.json) {
    printMachineResult("pack.info", "ok", { entry });
    return;
  }
  printPackEntry(entry);
  console.log(`  source: ${entry.repository}`);
  console.log(`  path:   ${entry.root}/${entry.id}`);
}

async function previewAndMaybeApplyPackChange(
  label: string,
  change: Awaited<ReturnType<typeof planPackAdd>>,
  options: PackCommandOptions,
): Promise<void> {
  if (options.dryRun) {
    if (options.json) {
      printMachineResult("pack.edit", "preview", {
        path: change.path,
        content: change.content,
      });
    } else {
      printConfigPreview(`${label} preview`, change.path, change.content);
    }
    return;
  }

  if (!options.json)
    printConfigPreview(`${label} will write`, change.path, change.content);
  if (
    !(await approveConfigChange("Write dryv.yaml changes?", {
      yes: options.yes,
      input: options.input,
      json: options.json,
    }))
  ) {
    if (options.json) {
      printMachineResult(
        "pack.edit",
        "input-required",
        {
          path: change.path,
          message: "use --yes to write dryv.yaml changes non-interactively",
        },
        CLI_DIAGNOSTIC.inputRequired,
      );
    } else {
      console.error(
        chalk.yellow(
          "DRYV_INPUT_REQUIRED: use --yes to write dryv.yaml non-interactively",
        ),
      );
    }
    process.exitCode = process.exitCode === 130 ? 130 : 2;
    return;
  }

  await applyConfigChange(change, true);
  if (options.json) {
    printMachineResult("pack.edit", "applied", { path: change.path });
  } else {
    console.log(chalk.green(`✓ Updated ${change.path}`));
  }
}

async function runPackAdd(
  id: string,
  options: PackCommandOptions,
): Promise<void> {
  const entry = catalogEntry(await loadCatalog(options.root), id);
  let activation = options.activation;
  if (activation === undefined) {
    const defaultActivation = entry.id.split("/").at(-1);
    if (!defaultActivation)
      throw new TypeError(`invalid pack catalog id: ${entry.id}`);
    activation = defaultActivation;
  }
  const destination = options.destination ?? `generated/${activation}`;
  const change = await planPackAdd({
    root: options.root,
    activation,
    packPath: entry.id,
    destination,
    sourceName: options.sourceName ?? "official",
    repository: entry.repository,
    ...(options.ref === undefined ? {} : { ref: options.ref }),
    sourceRoot: entry.root,
  });
  await previewAndMaybeApplyPackChange("Dryv pack add", change, options);
}

async function runActionAdd(
  preset: string,
  options: PackCommandOptions & {
    readonly destination: readonly string[];
    readonly name?: string;
  },
): Promise<void> {
  const change = await planActionAdd({
    root: options.root,
    preset,
    destinations: options.destination,
    ...(options.name === undefined ? {} : { name: options.name }),
  });
  await previewAndMaybeApplyPackChange("Dryv action add", change, options);
}

function runActionList(options: { readonly json: boolean }): void {
  if (options.json) {
    printMachineResult("action.list", "ok", { presets: ACTION_PRESETS });
    return;
  }
  for (const preset of ACTION_PRESETS) {
    console.log(
      `${chalk.bold(preset.id)}  ${chalk.dim(`(${preset.stage}, needs ${preset.needs})`)}`,
    );
    console.log(`  ${preset.title}`);
    console.log(chalk.dim(`  ${preset.description}`));
  }
  console.log(
    chalk.dim("\nAdd one: dryv action add <preset> [--destination <key>]"),
  );
}

async function runPackRemove(
  activation: string,
  options: PackCommandOptions,
): Promise<void> {
  await previewAndMaybeApplyPackChange(
    "Dryv pack remove",
    await planPackRemove(options.root, activation),
    options,
  );
}

async function runPackUpdate(options: PackCommandOptions): Promise<void> {
  await previewAndMaybeApplyPackChange(
    "Dryv pack update",
    await planPackUpdate(
      options.root,
      options.sourceName ?? "official",
      options.ref ?? "develop",
    ),
    options,
  );
}

async function runPackValidate(options: PackCommandOptions): Promise<void> {
  const entries = await loadCatalog(options.root);
  const result = {
    count: entries.length,
    ids: entries.map((entry) => entry.id),
  };
  if (options.json) printMachineResult("pack.validate", "ok", result);
  else
    console.log(
      chalk.green(
        `✓ Catalog contains ${entries.length} pack${entries.length === 1 ? "" : "s"}.`,
      ),
    );
}

function doctorMarker(issue: DoctorIssue): string {
  if (issue.severity === "error") return chalk.red("✖");
  if (issue.severity === "warning") return chalk.yellow("!");
  return chalk.green("✓");
}

async function runDoctor(options: DoctorCommandOptions): Promise<void> {
  const resolved = await optionsWithResolvedApi(options);
  options = resolved;
  const report = await buildDoctorReport(
    options.root,
    await apiClient(options.api),
  );
  if (options.json) {
    const hasErrors = report.issues.some((issue) => issue.severity === "error");
    printMachineResult("doctor", hasErrors ? "issues" : "ok", {
      report,
      apiResolution: resolved.apiResolution,
    });
    if (hasErrors) process.exitCode = 1;
    return;
  }
  console.log(chalk.bold("Dryv doctor"));
  console.log(chalk.dim(`  workspace ${report.workspace}`));
  console.log(
    chalk.dim(`  API ${options.api} (${resolved.apiResolution.source})`),
  );
  if (report.issues.length === 0) {
    console.log(chalk.green("✓ No issues found."));
    return;
  }
  for (const issue of report.issues) {
    console.log(`${doctorMarker(issue)} ${issue.id}`);
    console.log(`  ${issue.message}`);
    if (issue.remediation !== undefined)
      console.log(chalk.dim(`  fix: ${issue.remediation.command.join(" ")}`));
  }
  if (report.issues.some((issue) => issue.severity === "error"))
    process.exitCode = 1;
}

interface CleanCommandOptions {
  readonly root: string;
  readonly all: boolean;
  readonly global: boolean;
  readonly dryRun: boolean;
  readonly json: boolean;
}

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  const units = ["KB", "MB", "GB", "TB"];
  let value = bytes / 1024;
  let unit = 0;
  while (value >= 1024 && unit < units.length - 1) {
    value /= 1024;
    unit += 1;
  }
  return `${value.toFixed(1)} ${units[unit]}`;
}

async function runClean(options: CleanCommandOptions): Promise<void> {
  const report = await cleanStorage({
    ...(options.global ? {} : { root: options.root }),
    all: options.all,
    dryRun: options.dryRun,
  });
  if (options.json) {
    printMachineResult("clean", "ok", { report });
    return;
  }
  const verb = report.dryRun ? "Would remove" : "Removed";
  for (const entry of report.entries)
    console.log(
      `${chalk.dim(verb)} ${entry.path} ${chalk.dim(`(${formatBytes(entry.bytes)}, ${entry.reason})`)}`,
    );
  console.log(
    report.entries.length === 0
      ? chalk.green("✓ Nothing to clean.")
      : chalk.green(`✓ ${verb} ${formatBytes(report.bytes)}.`),
  );
}

async function runServerInfo(options: ServerInfoCommandOptions): Promise<void> {
  const resolved = await optionsWithResolvedApi(options);
  options = resolved;
  const info = await (await apiClient(options.api)).info();
  if (options.json) {
    printMachineResult("server.info", "ok", {
      api: {
        name: info.name,
        version: info.version,
        url: info.url,
        engineVersion: info.engine.engineVersion,
      },
      apiResolution: resolved.apiResolution,
      templateServers: info.templateServers,
    });
    return;
  }
  console.log(chalk.bold(`${info.name} ${info.version}`));
  console.log(`API:    ${info.url ?? options.api}`);
  console.log(
    `API source: ${resolved.apiResolution.source}${resolved.apiResolution.manifestPath === undefined ? "" : ` (${resolved.apiResolution.manifestPath})`}`,
  );
  console.log(`Engine: ${info.engine.engineVersion}`);
  console.log(
    chalk.bold(`\nTemplate Servers (${info.templateServers.length})`),
  );
  for (const server of info.templateServers) {
    const marker = server.ready ? chalk.green("●") : chalk.yellow("○");
    console.log(`  ${marker} ${server.name} ${chalk.dim(server.version)}`);
    console.log(chalk.dim(`      protocol ${server.protocolVersion}`));
    console.log(chalk.dim(`      HTTP     ${server.url}`));
  }
}

async function runServerPlugins(
  options: ServerInfoCommandOptions,
): Promise<void> {
  const resolved = await optionsWithResolvedApi(options);
  options = resolved;
  const info = await (await apiClient(options.api)).info();
  const result = {
    apiResolution: resolved.apiResolution,
    templateServers: info.templateServers,
  };
  if (options.json) {
    printMachineResult("server.plugins", "ok", result);
    return;
  }
  console.log(chalk.bold(`Template Servers (${info.templateServers.length})`));
  if (info.templateServers.length === 0) {
    console.log(chalk.dim("  none connected"));
    return;
  }
  for (const server of info.templateServers) {
    const marker = server.ready ? chalk.green("●") : chalk.yellow("○");
    console.log(`  ${marker} ${server.name} ${chalk.dim(server.version)}`);
    console.log(chalk.dim(`      protocol ${server.protocolVersion}`));
    console.log(chalk.dim(`      HTTP     ${server.url}`));
  }
}

async function runServerInspect(
  options: ServerManifestCommandOptions,
): Promise<void> {
  const manifestPath = defaultServerManifestPath(options.root);
  const checked = await validateServerManifest(manifestPath);
  if (options.json) {
    printMachineResult(
      "server.inspect",
      checked.diagnostics.length === 0 ? "ok" : "issues",
      {
        ...checked,
        developerDiagnostics: developerDiagnostics(
          "server",
          "server.inspect",
          checked.diagnostics,
        ),
      },
    );
    return;
  }
  console.log(chalk.bold(`Dryv server manifest · ${manifestPath}`));
  if (checked.manifest !== null) {
    for (const server of checked.manifest.servers) {
      console.log(`  ${server.kind} ${server.name} ${chalk.dim(server.url)}`);
      if (server.command.length > 0)
        console.log(chalk.dim(`    command ${server.command.join(" ")}`));
    }
  }
  printDeveloperDiagnostics(
    developerDiagnostics("server", "server.inspect", checked.diagnostics),
  );
}

async function runServerValidate(
  options: ServerManifestCommandOptions,
): Promise<void> {
  const manifestPath = defaultServerManifestPath(options.root);
  const checked = await validateServerManifest(manifestPath);
  const valid = !checked.diagnostics.some(
    (diagnostic) => diagnostic.severity === "error",
  );
  if (options.json) {
    printMachineResult(
      "server.validate",
      valid ? "valid" : "invalid",
      {
        ...checked,
        developerDiagnostics: developerDiagnostics(
          "server",
          "server.validate",
          checked.diagnostics,
        ),
      },
      valid
        ? null
        : (checked.diagnostics[0]?.code ?? CLI_DIAGNOSTIC.configurationInvalid),
    );
  } else if (valid) {
    console.log(chalk.green(`✓ Server manifest is valid.`));
    console.log(chalk.dim(`  ${manifestPath}`));
  } else {
    printDeveloperDiagnostics(
      developerDiagnostics("server", "server.validate", checked.diagnostics),
    );
  }
  if (!valid) process.exitCode = 1;
}

async function runServerDoctor(
  options: ServerDoctorCommandOptions,
): Promise<void> {
  if (
    options.launch &&
    !(await ensureTrustedForCommand(options.root, {
      json: options.json,
      input: options.input,
    }))
  )
    return;

  const resolved = await optionsWithResolvedApi(options);
  options = resolved;
  const manifestPath = defaultServerManifestPath(options.root);
  const checked = await validateServerManifest(manifestPath);
  const issues: ServerDiagnostic[] = [...checked.diagnostics];

  let apiInfo: Awaited<ReturnType<DryvApiClient["info"]>> | null = null;
  try {
    apiInfo = await (await apiClient(options.api)).info();
  } catch (error: unknown) {
    issues.push({
      code: "server.api.unreachable",
      severity: "error",
      message: error instanceof Error ? error.message : String(error),
      path: manifestPath,
    });
  }

  const templateServers =
    checked.manifest?.servers.filter(
      (server) => server.kind === "TEMPLATE_SERVER",
    ) ?? [];
  const templateResults: Awaited<
    ReturnType<typeof doctorTemplateServerRuntime>
  >[] = [];
  for (const server of templateServers) {
    const runtime = await doctorTemplateServerRuntime(
      options.root,
      server,
      manifestPath,
      options.launch,
    );
    templateResults.push(runtime);
    issues.push(...runtime.result.diagnostics);
  }

  const ready = !issues.some((issue) => issue.severity === "error");
  const payload = {
    manifestPath,
    api: options.api,
    apiResolution: resolved.apiResolution,
    manifest: checked.manifest,
    apiInfo,
    templateServers: templateResults,
    issues,
    developerDiagnostics: developerDiagnostics(
      "server",
      "server.doctor",
      issues,
    ),
  };
  if (options.json) {
    printMachineResult("server.doctor", ready ? "ready" : "issues", payload);
  } else {
    console.log(
      chalk.dim(`API ${options.api} (${resolved.apiResolution.source})`),
    );
    if (ready) {
      console.log(chalk.green("✓ Server runtime is ready."));
    } else {
      printDeveloperDiagnostics(
        developerDiagnostics("server", "server.doctor", issues),
      );
    }
  }
  if (!ready) process.exitCode = 1;
}

async function fileExists(target: string): Promise<boolean> {
  try {
    const info = await stat(target);
    return info.isFile();
  } catch {
    return false;
  }
}

const CHECK_ARTIFACT_FILES = Object.freeze([
  { artifact: "project" as const, file: "dryv.yaml" },
  { artifact: "pack" as const, file: "dryv.pack.yaml" },
  { artifact: "server" as const, file: "dryv.server.yaml" },
]);

async function detectCheckArtifacts(
  root: string,
  explicit: CheckCommandOptions["artifact"],
): Promise<readonly NonNullable<CheckCommandOptions["artifact"]>[]> {
  if (explicit !== undefined) return [explicit];
  const found: NonNullable<CheckCommandOptions["artifact"]>[] = [];
  for (const candidate of CHECK_ARTIFACT_FILES) {
    if (
      candidate.artifact === "server" &&
      (await fileExists(path.join(root, "dryv.yaml")))
    )
      continue;
    if (await fileExists(path.join(root, candidate.file)))
      found.push(candidate.artifact);
  }
  return Object.freeze(found);
}

async function resolveCheckTarget(
  target: string | undefined,
  fallbackRoot: string,
  explicit: CheckCommandOptions["artifact"],
): Promise<{
  readonly root: string;
  readonly found: readonly NonNullable<CheckCommandOptions["artifact"]>[];
  readonly mismatch: string | null;
}> {
  const resolved = path.resolve(target ?? fallbackRoot);
  try {
    const info = await stat(resolved);
    if (info.isFile()) {
      const matched = CHECK_ARTIFACT_FILES.find(
        (candidate) => candidate.file === path.basename(resolved),
      );
      if (matched === undefined) {
        return { root: path.dirname(resolved), found: [], mismatch: null };
      }
      if (explicit !== undefined && explicit !== matched.artifact) {
        return {
          root: path.dirname(resolved),
          found: [matched.artifact],
          mismatch: `explicit artifact ${explicit} does not match ${matched.file} (${matched.artifact})`,
        };
      }
      return {
        root: path.dirname(resolved),
        found: [matched.artifact],
        mismatch: null,
      };
    }
  } catch {
    // Missing targets are diagnosed below through normal artifact detection.
  }
  return {
    root: resolved,
    found: await detectCheckArtifacts(resolved, explicit),
    mismatch: null,
  };
}

async function runCheck(
  target: string | undefined,
  options: CheckCommandOptions,
): Promise<void> {
  const detected = await resolveCheckTarget(
    target,
    options.root,
    options.artifact,
  );
  const root = detected.root;
  const found = detected.found;

  if (detected.mismatch !== null) {
    const diagnostic = {
      code: "check.artifact.filename_mismatch",
      message: detected.mismatch,
      path: root,
    };
    if (options.json) {
      printMachineResult(
        "check",
        "invalid",
        {
          root,
          candidates: found,
          developerDiagnostics: developerDiagnostics(
            found[0] ?? "project",
            found[0] === "pack"
              ? "pack.validate"
              : found[0] === "server"
                ? "server.validate"
                : "project.validate",
            [diagnostic],
          ),
        },
        CLI_DIAGNOSTIC.configurationInvalid,
      );
    } else {
      printDeveloperDiagnostics(
        developerDiagnostics(
          found[0] ?? "project",
          found[0] === "pack"
            ? "pack.validate"
            : found[0] === "server"
              ? "server.validate"
              : "project.validate",
          [diagnostic],
        ),
      );
    }
    process.exitCode = 1;
    return;
  }

  if (found.length === 0) {
    const diagnostic = {
      code: "check.artifact.missing",
      message: "no Dryv artifact file found",
      path: root,
    };
    if (options.json) {
      printMachineResult(
        "check",
        "invalid",
        {
          root,
          candidates: found,
          developerDiagnostics: developerDiagnostics(
            "project",
            "project.validate",
            [diagnostic],
          ),
        },
        CLI_DIAGNOSTIC.configurationInvalid,
      );
    } else {
      printDeveloperDiagnostics(
        developerDiagnostics("project", "project.validate", [diagnostic]),
      );
    }
    process.exitCode = 1;
    return;
  }

  if (found.length > 1) {
    const message = `multiple Dryv artifacts found (${found.join(", ")}); pass --artifact`;
    const diagnostic = {
      code: "check.artifact.ambiguous",
      message,
      path: root,
    };
    if (options.json) {
      printMachineResult(
        "check",
        "invalid",
        {
          root,
          candidates: found,
          developerDiagnostics: developerDiagnostics(
            "project",
            "project.validate",
            [diagnostic],
          ),
        },
        CLI_DIAGNOSTIC.configurationInvalid,
      );
    } else {
      printDeveloperDiagnostics(
        developerDiagnostics("project", "project.validate", [diagnostic]),
      );
    }
    process.exitCode = 1;
    return;
  }

  const artifact = found.at(0);
  if (!artifact)
    throw new TypeError("resolved check target has no artifact kind");
  if (artifact === "project") {
    await runValidate({ ...options, root }, "check");
    return;
  }

  if (artifact === "pack") {
    const result = await validateLocalPack(await apiClient(options.api), root);
    const normalized = developerDiagnostics(
      "pack",
      "pack.validate",
      result.result.diagnostics,
    );
    if (options.json) {
      printMachineResult(
        "check",
        result.result.valid ? "valid" : "invalid",
        { artifact, result, developerDiagnostics: normalized },
        result.result.valid
          ? null
          : (result.result.diagnostics[0]?.code ??
              CLI_DIAGNOSTIC.configurationInvalid),
      );
    } else if (result.result.valid) {
      console.log(chalk.green("✓ Pack valid."));
    } else {
      printDeveloperDiagnostics(normalized);
    }
    if (!result.result.valid) process.exitCode = 1;
    return;
  }

  const checked = await validateServerManifest(
    path.join(root, "dryv.server.yaml"),
  );
  const valid = !checked.diagnostics.some(
    (diagnostic) => diagnostic.severity === "error",
  );
  if (options.json) {
    printMachineResult(
      "check",
      valid ? "valid" : "invalid",
      {
        artifact,
        ...checked,
        developerDiagnostics: developerDiagnostics(
          "server",
          "server.validate",
          checked.diagnostics,
        ),
      },
      valid
        ? null
        : (checked.diagnostics[0]?.code ?? CLI_DIAGNOSTIC.configurationInvalid),
    );
  } else {
    await runServerValidate({ root, json: false });
  }
  if (!valid) process.exitCode = 1;
}

async function runServerSetup(
  options: ServerSetupCommandOptions,
): Promise<void> {
  if (
    !(await ensureTrustedForCommand(options.root, {
      json: options.json,
      input: options.input,
    }))
  )
    return;
  const templates = options.template.map(parseTemplateServerEndpoint);
  const change = await planServerSetup({
    root: options.root,
    output: options.output,
    apiName: options.name,
    apiUrl: options.url,
    templates,
  });

  if (options.dryRun) {
    if (options.json) {
      printMachineResult("server.setup", "preview", {
        path: change.path,
        content: change.content,
      });
    } else {
      printConfigPreview(
        "Dryv server setup preview",
        change.path,
        change.content,
      );
    }
    return;
  }

  if (!options.json)
    printConfigPreview(
      "Dryv server setup will write",
      change.path,
      change.content,
    );
  if (!(await approveConfigChange("Update servers in dryv.yaml?", options))) {
    if (options.json) {
      printMachineResult(
        "server.setup",
        "input-required",
        {
          path: change.path,
          message: "use --yes to write the manifest non-interactively",
        },
        CLI_DIAGNOSTIC.inputRequired,
      );
    } else {
      console.error(
        chalk.yellow(
          "DRYV_INPUT_REQUIRED: use --yes to write the manifest non-interactively",
        ),
      );
    }
    process.exitCode = process.exitCode === 130 ? 130 : 2;
    return;
  }

  await applyConfigChange(change, true);
  if (options.json) {
    printMachineResult("server.setup", "applied", { path: change.path });
  } else {
    console.log(chalk.green(`✓ Wrote ${change.path}`));
    console.log(
      chalk.dim(
        "Self-hosted container/Compose deployment remains a release/deployment concern; this command only writes explicit Dryv server wiring.",
      ),
    );
  }
}

function printTrustRequired(status: WorkspaceTrustStatus, json: boolean): void {
  if (json) {
    printMachineResult(
      "trust",
      "trust-required",
      trustRequiredResult(status),
      CLI_DIAGNOSTIC.trustRequired,
    );
  } else {
    console.error(chalk.red("DRYV_TRUST_REQUIRED"));
    console.error(`  Workspace: ${status.canonicalPath}`);
    console.error(
      "  This workspace is not trusted for project-controlled Dryv execution.",
    );
    console.error(
      "  Interactive commands prompt automatically; automation can run dryv trust --yes first.",
    );
  }
  process.exitCode = 2;
}

async function ensureTrustedForCommand(
  root: string,
  options: { readonly json?: boolean; readonly input?: boolean } = {},
): Promise<boolean> {
  const policy = defaultInteractionPolicy({
    input: options.input ?? true,
    yes: false,
    json: options.json === true,
    quiet: false,
  });

  try {
    const result = await ensureWorkspaceTrust(root, policy, async (status) => {
      console.log(
        chalk.bold(
          "Dryv needs permission to execute project-controlled operations.",
        ),
      );
      console.log(`\nWorkspace\n  ${status.canonicalPath}`);
      console.log("\nThis may include");
      console.log("  author/compiler execution");
      console.log("  dependency installation");
      console.log("  generated-file actions");
      console.log("  final commands");
      console.log(
        chalk.dim(
          "\nTrust is stored locally on this machine and is not written into the project.",
        ),
      );
      return await confirmPrompt("Trust this workspace and continue?", policy);
    });

    if (result.status === "trusted") {
      if (result.granted) {
        console.log(
          chalk.green(`✓ Trusted workspace: ${result.trust.canonicalPath}`),
        );
      }
      return true;
    }

    if (result.status === "declined") {
      console.error(chalk.yellow("Workspace remains untrusted."));
      process.exitCode = 2;
      return false;
    }

    printTrustRequired(result.trust, options.json === true);
    return false;
  } catch (error: unknown) {
    if (error instanceof PromptCancelled) {
      console.log(chalk.dim("Workspace trust cancelled."));
      process.exitCode = 130;
      return false;
    }
    throw error;
  }
}

async function runTrustGrant(options: TrustCommandOptions): Promise<void> {
  const before = await workspaceTrustStatus(options.root);
  if (before.trusted) {
    if (options.json)
      printMachineResult("trust.grant", "trusted", {
        workspace: before.canonicalPath,
      });
    else
      console.log(
        chalk.green(`✓ Workspace already trusted: ${before.canonicalPath}`),
      );
    return;
  }
  const policy = defaultInteractionPolicy(options);
  let approved = options.yes;
  if (!approved && policy.canPrompt) {
    try {
      console.log(
        chalk.bold(
          "This workspace may execute project-controlled Dryv operations.",
        ),
      );
      console.log(`\nWorkspace\n  ${before.canonicalPath}`);
      console.log(
        "\nPotential execution\n  author/compiler\n  dependency installation\n  generated-file actions\n  final commands",
      );
      approved = await confirmPrompt("Trust this workspace?", policy);
    } catch (error: unknown) {
      if (!(error instanceof PromptCancelled)) throw error;
      process.exitCode = 130;
      return;
    }
  }
  if (!approved) {
    if (options.json)
      printMachineResult(
        "trust.grant",
        "trust-required",
        trustRequiredResult(before),
        CLI_DIAGNOSTIC.trustRequired,
      );
    else
      console.error(
        "DRYV_TRUST_REQUIRED: use dryv trust --yes to grant trust non-interactively",
      );
    process.exitCode = 2;
    return;
  }
  const status = await trustWorkspace(options.root);
  if (options.json) {
    printMachineResult("trust.grant", "trusted", {
      workspace: status.canonicalPath,
    });
    return;
  }
  console.log(chalk.green(`✓ Trusted workspace: ${status.canonicalPath}`));
}

async function runTrustStatus(options: TrustCommandOptions): Promise<void> {
  const status = await workspaceTrustStatus(options.root);
  if (options.json) {
    printMachineResult(
      "trust.status",
      status.trusted ? "trusted" : "untrusted",
      {
        workspace: status.canonicalPath,
        trustedAt: status.record?.trustedAt ?? null,
      },
    );
    return;
  }
  console.log(
    status.trusted
      ? chalk.green(`✓ Trusted workspace: ${status.canonicalPath}`)
      : chalk.yellow(`Untrusted workspace: ${status.canonicalPath}`),
  );
}

async function runTrustRevoke(options: TrustCommandOptions): Promise<void> {
  const status = await revokeWorkspaceTrust(options.root);
  if (options.json) {
    printMachineResult("trust.revoke", "untrusted", {
      workspace: status.canonicalPath,
    });
    return;
  }
  console.log(
    chalk.green(`✓ Revoked workspace trust: ${status.canonicalPath}`),
  );
}

function activityMarker(event: ActivityEvent): string {
  if (event.kind.endsWith(".failed")) return chalk.red("✖");
  if (event.kind.endsWith(".completed")) return chalk.green("✓");
  if (event.kind.endsWith(".started")) return chalk.cyan("→");
  if (event.kind.endsWith(".disconnected")) return chalk.yellow("○");
  if (event.kind.endsWith(".connected")) return chalk.green("●");
  if (event.kind === "generation.diagnostic") return chalk.yellow("!");
  return chalk.dim("·");
}

function printActivity(event: ActivityEvent): void {
  const stream =
    event.stream.kind === "system"
      ? "system"
      : `${event.stream.kind}:${event.stream.id ?? "?"}`;
  console.log(
    `${chalk.dim(String(event.sequence).padStart(4))} ${activityMarker(event)} ${activitySummary(event)} ${chalk.dim(`[${stream}]`)}`,
  );
}

async function waitForWatchStop(session: DryvClientSession): Promise<void> {
  let resolveSignal: (() => void) | null = null;
  const signal = new Promise<void>((resolve) => {
    resolveSignal = resolve;
  });
  const stop = (): void => resolveSignal?.();
  process.once("SIGINT", stop);
  process.once("SIGTERM", stop);
  try {
    await Promise.race([signal, session.waitUntilClosed()]);
  } finally {
    process.off("SIGINT", stop);
    process.off("SIGTERM", stop);
  }
}

async function runWatch(options: WatchCommandOptions): Promise<void> {
  const snapshot = await loadDryvWorkspace(options.root);
  const connected = await connectProjectSession(options.api, snapshot.root, {
    afterSequence: options.fromNow ? null : 0,
    onActivity: printActivity,
  });

  try {
    console.log(chalk.bold("Watching Dryv project activity"));
    console.log(`  project ${chalk.cyan(connected.projectSessionId)}`);
    console.log(`  client  ${chalk.dim(connected.session.sessionId)}`);
    if (options.system) {
      await connected.session.subscribe(
        new ActivityStreamRef("system"),
        options.fromNow ? null : 0,
      );
      console.log(chalk.dim("  + system / Template Server activity"));
    }
    console.log(chalk.dim("Press Ctrl+C to stop.\n"));
    await waitForWatchStop(connected.session);
  } finally {
    connected.client.clearActivity();
    await connected.session.close();
  }
}

async function runValidate(
  options: CommonCommandOptions,
  machineOperation: "validate" | "check" = "validate",
): Promise<void> {
  const resolved = await optionsWithResolvedApi(options);
  options = resolved;
  if (
    !(await ensureTrustedForCommand(options.root, {
      json: options.json,
      input: options.input,
    }))
  )
    return;
  const { client, request, snapshot, session } =
    await createWorkspaceRequest(options);
  let build: AuthoringBuildReference | null = null;
  let sourceBuilds: readonly SourceAuthoringBuild[] = [];
  try {
    const prepared = await prepareRuntimeForOperation(
      client,
      snapshot,
      preparationOptions(options),
    );
    build = prepared.build;
    sourceBuilds = prepared.sourceBuilds;
    const result = await client.validate(
      request,
      build,
      sourceBuildRefs(sourceBuilds),
    );
    if (options.json) {
      printMachineResult(
        machineOperation,
        result.valid ? "valid" : "invalid",
        {
          artifact: "project",
          valid: result.valid,
          diagnostics: result.diagnostics,
          developerDiagnostics: developerDiagnostics(
            "project",
            "project.validate",
            result.diagnostics,
          ),
          apiResolution: resolved.apiResolution,
        },
        result.valid ? null : CLI_DIAGNOSTIC.configurationInvalid,
      );
    } else {
      printDiagnostics(result.diagnostics);
      if (result.valid) printSuccess("Dryv inputs are valid.");
    }
    if (!result.valid) process.exitCode = 1;
  } finally {
    await closeProjectConnection(client, session, build, sourceBuilds);
  }
}

async function runPlan(options: CommonCommandOptions): Promise<void> {
  options = await optionsWithResolvedApi(options);
  if (
    !(await ensureTrustedForCommand(options.root, {
      json: options.json,
      input: options.input,
    }))
  )
    return;
  const { client, request, snapshot, session } = await createWorkspaceRequest(
    options,
    true,
  );
  const prefetch = new CurrentContentPrefetch(snapshot.root);
  const collector = new GenerationCollector(
    liveArtifactProgress(!options.json, (artifact) => prefetch.start(artifact)),
  );
  let diagnosticCount = 0;
  let generationEvidence: GenerationEvidence | null = null;
  let build: AuthoringBuildReference | null = null;
  let sourceBuilds: readonly SourceAuthoringBuild[] = [];
  try {
    const prepared = await prepareRuntimeForOperation(
      client,
      snapshot,
      preparationOptions(options),
    );
    build = prepared.build;
    sourceBuilds = prepared.sourceBuilds;
    await client.generate(
      request,
      (event) => {
        collector.accept(event);
        if (event instanceof GenerationCompleted)
          generationEvidence = event.evidence;
        else if (event instanceof GenerationDiagnostic) {
          diagnosticCount += 1;
          if (!options.json) printDiagnostic(event.diagnostic);
        }
      },
      build,
      await previousGenerationEvidence(snapshot.root),
      sourceBuildRefs(sourceBuilds),
    );
  } finally {
    await closeProjectConnection(client, session, build, sourceBuilds);
  }
  const produced = collector.finish();
  const artifacts = [
    ...produced,
    ...(await staleDeleteArtifacts(snapshot.root, produced)),
  ];
  const changes = await inspectArtifactChanges(
    snapshot.root,
    artifacts,
    prefetch,
  );
  const baselineDigests = await receiptArtifactDigests(snapshot.root);
  const conflicts = generationConflicts(
    await buildDriftFacts(snapshot.root, artifacts, baselineDigests),
  );
  const unresolvedConflicts = reportedConflicts(conflicts, options.conflicts);
  const pending = changes.filter(
    (change) => change.kind !== "unchanged" && change.kind !== "skip",
  );
  const evidence = buildEvidenceSnapshot(
    request.requestId,
    artifacts,
    diagnosticCount,
    generationEvidence,
  );
  const bundle = buildSavedPlanBundle(request.requestId, changes, evidence);
  await writeSavedPlanBundle(snapshot.root, bundle, changes);

  if (options.json) {
    printMachineResult("plan", "saved", {
      planId: bundle.planId,
      pending: pending.length,
      conflicts: unresolvedConflicts,
      artifactCount: bundle.artifacts.length,
      artifacts: bundle.artifacts,
      evidence: bundle.evidence,
    });
    return;
  }

  if (pending.length === 0) {
    printSuccess(
      `Plan ${bundle.planId} saved; generated output already matches the workspace.`,
    );
    return;
  }
  console.log(chalk.bold(`\nSaved plan ${bundle.planId}`));
  console.log(
    chalk.dim(
      `  ${pending.length} managed generated change${pending.length === 1 ? "" : "s"} ready for apply`,
    ),
  );
  if (unresolvedConflicts.length > 0) {
    console.log(chalk.yellow(`\n${conflictSummary(unresolvedConflicts)}`));
  }
  for (const change of pending.slice(0, 20)) {
    console.log(`  ${chalk.cyan("→")} ${change.artifact.path}`);
  }
  if (pending.length > 20)
    console.log(chalk.dim(`  … ${pending.length - 20} more`));
  console.log(
    chalk.dim(
      `\nApply later: dryv apply ${bundle.planId} --root ${snapshot.root}${options.conflicts === "overwrite" ? " --conflicts overwrite" : ""}`,
    ),
  );
}

function planArtifactContent(
  kind: "text" | "binary" | "delete",
  blob: Uint8Array | null,
): string | Uint8Array | null {
  if (kind === "delete") return null;
  if (blob === null)
    throw new TypeError("saved write artifact is missing its blob");
  return kind === "text" ? Buffer.from(blob).toString("utf8") : blob;
}

async function savedPlanArtifacts(
  root: string,
  planId: string,
): Promise<readonly GeneratedArtifact[]> {
  const bundle = await readSavedPlanBundle(root, planId);
  const artifacts: GeneratedArtifact[] = [];
  for (const artifact of bundle.artifacts) {
    const blob =
      artifact.blobDigest === null
        ? null
        : await readSavedPlanBlob(root, planId, artifact.blobDigest);
    artifacts.push(
      new GeneratedArtifact(
        artifact.id,
        artifact.path,
        artifact.action,
        planArtifactContent(artifact.kind, blob),
        [],
        artifact.kind,
        "managed",
        artifact.pack,
        artifact.artifact,
        artifact.role,
      ),
    );
  }
  return Object.freeze(artifacts);
}

async function assertSavedPlanPreconditions(
  root: string,
  bundlePlanId: string,
): Promise<readonly ArtifactChange[]> {
  const bundle = await readSavedPlanBundle(root, bundlePlanId);
  const artifacts = await savedPlanArtifacts(root, bundlePlanId);
  const changes = await inspectArtifactChanges(root, artifacts);
  const expectedByPath = new Map(
    bundle.artifacts.map((artifact) => [
      artifact.path,
      artifact.expectedCurrentDigest,
    ]),
  );
  const stale: string[] = [];
  for (const change of changes) {
    const expected = expectedByPath.get(change.artifact.path);
    if (expected === undefined) continue;
    const actual = await currentDigest(root, change.artifact.path);
    if (actual !== expected)
      stale.push(
        `${change.artifact.path} expected ${expected}, found ${actual}`,
      );
  }
  if (stale.length > 0)
    throw new Error(`saved plan is stale:\n${stale.join("\n")}`);
  return changes;
}

function determinantKey(kind: string, subject: string): string {
  return `${kind}\0${subject}`;
}

function artifactDeterminants(
  evidence: GenerationEvidence | null,
  artifactId: string,
): Map<string, string> {
  const artifact = evidence?.trace.artifacts.find(
    (item) => item.artifact === artifactId,
  );
  const result = new Map<string, string>();
  for (const determinant of artifact?.determinants ?? []) {
    if (determinant.kind === "rendered") continue;
    result.set(
      determinantKey(determinant.kind, determinant.subject),
      determinant.digest,
    );
  }
  return result;
}

async function assertGenerationInputPreconditions(
  options: CommonCommandOptions,
  bundlePlanId: string,
): Promise<void> {
  const bundle = await readSavedPlanBundle(options.root, bundlePlanId);
  const current = await desiredGenerationFacts(options);
  const currentByPath = new Map(
    (current.evidence?.artifacts ?? []).map((artifact) => [
      artifact.path,
      artifact,
    ]),
  );
  const stale: string[] = [];
  for (const artifact of bundle.artifacts) {
    const currentArtifact = currentByPath.get(artifact.path);
    if (currentArtifact === undefined) {
      stale.push(
        `${artifact.path} no longer appears in current generation evidence`,
      );
      continue;
    }
    const savedDeterminants = artifactDeterminants(
      bundle.evidence.evidence,
      artifact.id,
    );
    const currentDeterminants = artifactDeterminants(
      current.evidence,
      currentArtifact.id,
    );
    for (const [key, savedDigest] of savedDeterminants) {
      const currentDigestValue = currentDeterminants.get(key);
      if (currentDigestValue !== savedDigest)
        stale.push(
          `${artifact.path} generation input changed for ${key.replace("\0", " ")}`,
        );
    }
    for (const key of currentDeterminants.keys()) {
      if (!savedDeterminants.has(key))
        stale.push(
          `${artifact.path} generation input added for ${key.replace("\0", " ")}`,
        );
    }
  }
  if (stale.length > 0)
    throw new Error(
      `saved plan generation inputs are stale:\n${stale.join("\n")}`,
    );
}

async function runApply(
  planId: string,
  options: CommonCommandOptions,
): Promise<void> {
  if (
    !(await ensureTrustedForCommand(options.root, {
      json: options.json,
      input: options.input,
    }))
  )
    return;
  let changes: readonly ArtifactChange[];
  try {
    await assertGenerationInputPreconditions(options, planId);
    changes = await assertSavedPlanPreconditions(options.root, planId);
  } catch (error: unknown) {
    const message = error instanceof Error ? error.message : String(error);
    if (options.json) {
      printMachineResult(
        "apply",
        "stale",
        { planId, message },
        CLI_DIAGNOSTIC.planStale,
      );
    } else {
      console.log(chalk.red(message));
    }
    process.exitCode = 3;
    return;
  }
  const baselineDigests = await receiptArtifactDigests(options.root);
  const conflicts = generationConflicts(
    await buildDriftFacts(
      options.root,
      changes.map((change) => change.artifact),
      baselineDigests,
    ),
  );
  let conflictResolution: ConflictResolution = "block";
  try {
    conflictResolution = await selectConflictResolution(options, conflicts);
  } catch (error: unknown) {
    if (!(error instanceof PromptCancelled)) throw error;
    if (options.json) {
      printMachineResult("apply", "cancelled", { planId, conflicts });
    } else {
      console.log(chalk.dim("No generated files changed."));
    }
    process.exitCode = 130;
    return;
  }
  if (conflicts.length > 0 && conflictResolution === "block") {
    if (options.json) {
      printMachineResult(
        "apply",
        "conflict",
        { planId, conflicts },
        CLI_DIAGNOSTIC.managedConflict,
      );
    } else {
      console.log(chalk.yellow(conflictSummary(conflicts)));
    }
    process.exitCode = 4;
    return;
  }
  const conflictPaths = new Set(conflicts.map((conflict) => conflict.path));
  const applyChanges =
    conflictResolution === "keep"
      ? changes.filter((change) => !conflictPaths.has(change.artifact.path))
      : changes;
  const applyPending = applyChanges.filter(
    (change) => change.kind !== "unchanged" && change.kind !== "skip",
  );
  const unresolvedConflicts = reportedConflicts(conflicts, conflictResolution);
  if (applyPending.length === 0 && unresolvedConflicts.length > 0) {
    if (options.json) {
      printMachineResult("apply", "kept-conflicts", {
        planId,
        applied: 0,
        conflicts,
      });
    } else {
      printSuccess(
        `Kept manual edits in ${conflicts.length} conflicting managed file${conflicts.length === 1 ? "" : "s"}.`,
      );
    }
    return;
  }
  if (applyPending.length === 0) {
    if (options.json) {
      printMachineResult("apply", "unchanged", {
        planId,
        applied: 0,
        conflicts: unresolvedConflicts,
      });
    } else {
      printSuccess(`Plan ${planId} already matches the workspace.`);
    }
    return;
  }
  await prepareRunLog(options.root, planId);
  await writeApplyJournal(
    options.root,
    buildApplyJournal(planId, applyPending),
    applyPending,
  );
  const applied = await applyArtifactChanges(options.root, applyChanges, {
    baselineDigests,
    conflictResolution,
  });
  const bundle = await readSavedPlanBundle(options.root, planId);
  await writeLastAppliedReceipt(
    options.root,
    buildLastAppliedReceipt(planId, applied, bundle.evidence),
  );
  if (options.json) {
    printMachineResult("apply", "applied", {
      planId,
      applied: applied.length,
      conflicts: unresolvedConflicts,
      kept: conflictResolution === "keep" ? conflicts : [],
    });
  } else {
    printSuccess(
      `Applied ${applied.length} generated change${applied.length === 1 ? "" : "s"} from plan ${planId}.`,
    );
    if (conflictResolution === "keep" && conflicts.length > 0)
      console.log(
        chalk.yellow(
          `Kept manual edits in ${conflicts.length} conflicting managed file(s).`,
        ),
      );
  }
}

async function runUndo(options: LocalStateCommandOptions): Promise<void> {
  const receipt = await readLastAppliedReceipt(options.root);
  const journal = await readApplyJournal(options.root, receipt.runId);
  const appliedByPath = new Map(
    receipt.artifacts.map((artifact) => [
      artifact.path,
      artifact.appliedDigest,
    ]),
  );
  const stale: string[] = [];
  for (const entry of journal.entries) {
    const expected = appliedByPath.get(entry.path);
    const actual = await currentDigest(options.root, entry.path);
    if (expected !== undefined && actual !== expected)
      stale.push(`${entry.path} expected ${expected}, found ${actual}`);
  }
  if (stale.length > 0) {
    const message = `cannot undo because generated files changed:\n${stale.join("\n")}`;
    if (options.json) {
      printMachineResult(
        "undo",
        "stale",
        { runId: receipt.runId, message },
        CLI_DIAGNOSTIC.undoStale,
      );
    } else {
      console.log(chalk.red(message));
    }
    process.exitCode = 3;
    return;
  }

  const artifacts: GeneratedArtifact[] = [];
  for (const entry of journal.entries) {
    const blob =
      entry.previousBlobDigest === null
        ? null
        : await readJournalBlob(
            options.root,
            receipt.runId,
            entry.previousBlobDigest,
          );
    const content =
      entry.previousKind === "missing"
        ? null
        : entry.previousKind === "text"
          ? Buffer.from(blob ?? new Uint8Array()).toString("utf8")
          : (blob ?? new Uint8Array());
    artifacts.push(
      new GeneratedArtifact(
        entry.id,
        entry.path,
        entry.previousKind === "missing" ? "delete" : "write",
        content,
        [],
        entry.previousKind === "missing" ? "delete" : entry.previousKind,
      ),
    );
  }
  const changes = await inspectArtifactChanges(options.root, artifacts);
  const applied = await applyArtifactChanges(options.root, changes);
  await writeLastAppliedReceipt(
    options.root,
    buildLastAppliedReceipt(`undo-${receipt.runId}`, applied, null),
  );
  if (options.json) {
    printMachineResult("undo", "undone", {
      runId: receipt.runId,
      applied: applied.length,
    });
  } else {
    printSuccess(
      `Undid ${applied.length} generated change${applied.length === 1 ? "" : "s"} from ${receipt.runId}.`,
    );
  }
}

async function desiredGenerationFacts(
  options: CommonCommandOptions,
  formatted = false,
): Promise<{
  readonly snapshot: WorkspaceSnapshot;
  readonly artifacts: readonly GeneratedArtifact[];
  readonly evidence: GenerationEvidence | null;
  readonly changeAnalysis: ChangeAnalysis | null;
  readonly evidenceUnavailable: boolean;
  readonly receiptArtifacts: Map<string, string>;
}> {
  const { client, request, snapshot, session } = await createWorkspaceRequest(
    options,
    true,
  );
  const collector = new GenerationCollector(
    liveArtifactProgress(!options.json),
  );
  let build: AuthoringBuildReference | null = null;
  let sourceBuilds: readonly SourceAuthoringBuild[] = [];
  let evidence: GenerationEvidence | null = null;
  let changeAnalysis: ChangeAnalysis | null = null;
  let actions: readonly ResolvedAction[] = [];
  try {
    const prepared = await prepareRuntimeForOperation(
      client,
      snapshot,
      preparationOptions(options),
    );
    build = prepared.build;
    sourceBuilds = prepared.sourceBuilds;
    await client.generate(
      request,
      (event) => {
        collector.accept(event);
        if (event instanceof GenerationCompleted) {
          actions = event.actions;
          evidence = event.evidence;
          changeAnalysis = event.changeAnalysis;
        }
      },
      build,
      await previousGenerationEvidence(snapshot.root),
      sourceBuildRefs(sourceBuilds),
    );
  } finally {
    await closeProjectConnection(client, session, build, sourceBuilds);
  }
  let receiptArtifacts = new Map<string, string>();
  let evidenceUnavailable = false;
  try {
    const receipt = await readLastAppliedReceipt(snapshot.root);
    receiptArtifacts = new Map(
      receipt.artifacts.map((artifact) => [
        artifact.path,
        artifact.appliedDigest,
      ]),
    );
  } catch {
    evidenceUnavailable = true;
  }
  const generated = collector.finish();
  const output = formatted
    ? await applyFileActions(snapshot.root, generated, actions)
    : null;
  if (output?.failures.some((failure) => !failure.invocation.optional))
    throw new Error("file actions failed during approved comparison");
  return {
    snapshot,
    artifacts: output?.artifacts ?? generated,
    evidence,
    changeAnalysis,
    evidenceUnavailable,
    receiptArtifacts,
  };
}

async function driftFacts(
  options: CommonCommandOptions,
): Promise<readonly DriftFact[]> {
  const desired = await desiredGenerationFacts(options);
  return buildDriftFacts(
    desired.snapshot.root,
    desired.artifacts,
    desired.receiptArtifacts,
  );
}

async function runStatus(options: StatusCommandOptions): Promise<void> {
  if (
    !(await ensureTrustedForCommand(options.root, {
      json: options.json,
      input: options.input,
    }))
  )
    return;
  const facts = await driftFacts(options);
  const counts = new Map<DriftKind, number>();
  for (const fact of facts)
    counts.set(fact.classification, (counts.get(fact.classification) ?? 0) + 1);
  if (options.json) {
    printMachineResult("status", "ok", { facts });
    return;
  }
  console.log(chalk.bold("Generated output"));
  console.log(
    `  ${chalk.green("✓")} ${(counts.get("unchanged") ?? 0).toString().padStart(4)} current`,
  );
  console.log(
    `  ${chalk.yellow("!")} ${(counts.get("generation-change-only") ?? 0).toString().padStart(4)} generation changes`,
  );
  console.log(
    `  ${chalk.yellow("!")} ${(counts.get("manual-drift-only") ?? 0).toString().padStart(4)} manually modified`,
  );
  console.log(
    `  ${chalk.yellow("!")} ${(counts.get("manual-drift-and-generation-change") ?? 0).toString().padStart(4)} drift and generation changes`,
  );
  console.log(
    `    ${facts
      .filter((fact) => fact.ownership === "scaffold")
      .length.toString()
      .padStart(4)} project-owned`,
  );
  if ((counts.get("evidence-unavailable") ?? 0) > 0) {
    console.log(
      chalk.dim(
        `    ${(counts.get("evidence-unavailable") ?? 0).toString().padStart(4)} evidence unavailable`,
      ),
    );
  }
  const stale = facts.some(
    (fact) =>
      fact.ownership === "managed" && fact.classification !== "unchanged",
  );
  console.log(chalk.bold("\nResult"));
  console.log(
    stale
      ? chalk.yellow("  generated output is stale")
      : chalk.green("  generated output is current"),
  );
}

async function runWhy(
  targetPath: string,
  options: WhyCommandOptions,
): Promise<void> {
  if (
    !(await ensureTrustedForCommand(options.root, {
      json: options.json,
      input: options.input,
    }))
  )
    return;
  const desired = await desiredGenerationFacts(options);
  const facts = await buildDriftFacts(
    desired.snapshot.root,
    desired.artifacts,
    desired.receiptArtifacts,
  );
  const fact = facts.find((item) => item.path === targetPath);
  if (fact === undefined) {
    const message = `${targetPath}: no generated artifact evidence found`;
    if (options.json) {
      printMachineResult(
        "why",
        "not-found",
        { path: targetPath, message },
        CLI_DIAGNOSTIC.notFound,
      );
    } else {
      console.log(chalk.yellow(message));
    }
    process.exitCode = 1;
    return;
  }
  const explanation = explainArtifact(
    fact,
    desired.evidence,
    desired.changeAnalysis,
  );
  if (options.json) {
    printMachineResult("why", "ok", { path: targetPath, explanation });
    return;
  }
  console.log(chalk.bold(targetPath));
  console.log(`\nOwnership\n  ${explanation.ownership}`);
  console.log(`\nArtifact\n  ${explanation.artifactId}`);
  console.log(`  pack:      ${explanation.pack ?? "unavailable"}`);
  console.log(`  pack key:  ${explanation.packKey ?? "unavailable"}`);
  console.log(`  template:  ${explanation.template ?? "unavailable"}`);
  console.log(`  selection: ${explanation.selection ?? "unavailable"}`);
  console.log(`\nCurrent state\n  ${explanation.drift.classification}`);
  if (explanation.conflict)
    console.log(
      chalk.yellow(
        "\nApply is blocked until you choose --conflicts overwrite or --conflicts keep.",
      ),
    );
  console.log("\nSemantic subjects");
  for (const subject of explanation.subjects.slice(0, 20))
    console.log(`  ${subject}`);
  if (explanation.subjects.length === 0) console.log("  unavailable");
  if (explanation.subjects.length > 20)
    console.log(chalk.dim(`  ... ${explanation.subjects.length - 20} more`));
  console.log("\nSymbols");
  for (const symbol of explanation.symbols.slice(0, 20))
    console.log(`  ${symbol}`);
  if (explanation.symbols.length === 0) console.log("  unavailable");
  if (explanation.symbols.length > 20)
    console.log(chalk.dim(`  ... ${explanation.symbols.length - 20} more`));
  console.log("\nGenerated dependencies");
  for (const dependency of explanation.dependencies.slice(0, 20))
    console.log(`  ${dependency}`);
  if (explanation.dependencies.length === 0) console.log("  none");
  if (explanation.dependencies.length > 20)
    console.log(
      chalk.dim(`  ... ${explanation.dependencies.length - 20} more`),
    );
  console.log("\nExports");
  for (const item of explanation.exports.slice(0, 20)) console.log(`  ${item}`);
  if (explanation.exports.length === 0) console.log("  none");
  if (explanation.exports.length > 20)
    console.log(chalk.dim(`  ... ${explanation.exports.length - 20} more`));
  console.log("\nEngine causes");
  for (const cause of explanation.causes.slice(0, 20))
    console.log(`  ${cause.id} ${cause.kind} ${cause.subject}`);
  if (explanation.causes.length === 0) console.log("  unavailable");
  if (explanation.causes.length > 20)
    console.log(chalk.dim(`  ... ${explanation.causes.length - 20} more`));
  console.log("\nGenerated dependents");
  for (const effect of explanation.generatedDependents.slice(0, 20))
    console.log(`  ${effect.artifact}`);
  if (explanation.generatedDependents.length === 0) console.log("  none");
  if (explanation.generatedDependents.length > 20)
    console.log(
      chalk.dim(`  ... ${explanation.generatedDependents.length - 20} more`),
    );
  console.log("\nAuthoring source");
  for (const item of explanation.authoringProvenance.slice(0, 20))
    console.log(`  ${item}`);
  if (explanation.authoringProvenance.length === 0)
    console.log("  unavailable");
  if (explanation.authoringProvenance.length > 20)
    console.log(
      chalk.dim(`  ... ${explanation.authoringProvenance.length - 20} more`),
    );
  console.log(`\nProject-owned references\n  ${explanation.projectImpact}`);
}

async function runExplainChange(
  runId: string | undefined,
  options: StatusCommandOptions,
): Promise<void> {
  if (
    !(await ensureTrustedForCommand(options.root, {
      json: options.json,
      input: options.input,
    }))
  )
    return;
  if (options.baseline === "approved") {
    options = await optionsWithResolvedApi(options);
    const desired = await desiredGenerationFacts(options, true);
    if (desired.evidence === null)
      throw new Error(
        "generation evidence is unavailable for approved comparison",
      );
    const result = await explainApprovedChanges(
      {
        root: options.root,
        api: options.api,
        apps: options.app ?? [],
        stores: options.store ?? [],
        fullDiff: options.diff === "full",
      },
      desired.artifacts,
      desired.evidence,
    );
    if (options.json) printMachineResult("explain.change", "ok", result);
    else {
      for (const scope of result.scopes) {
        console.log(scope.scope);
        for (const cause of scope.analysis.causes)
          console.log(`  ${cause.kind}: ${cause.subject}`);
        for (const file of scope.files)
          console.log(
            file.patch ??
              `  ${file.comparison}: ${file.path}${file.binary ? " (binary)" : ""}`,
          );
      }
    }
    if (options.check && result.changed) process.exitCode = 2;
    return;
  }
  if (runId !== undefined) {
    if (options.json) {
      printMachineResult("explain.change", "unavailable", {
        runId,
        analysisAvailable: false,
        message: "historical ChangeAnalysis is unavailable for this run",
      });
      return;
    }
    console.log(
      chalk.yellow(
        `ChangeAnalysis is unavailable for historical run ${runId}.`,
      ),
    );
    process.exitCode = 1;
    return;
  }
  const desired = await desiredGenerationFacts(options);
  const explanation = explainChange(desired.changeAnalysis);
  const conflicts = generationConflicts(
    await buildDriftFacts(
      desired.snapshot.root,
      desired.artifacts,
      desired.receiptArtifacts,
    ),
  );
  if (options.json) {
    printMachineResult(
      "explain.change",
      explanation.analysisAvailable ? "ok" : "unavailable",
      { explanation, conflicts },
    );
    return;
  }
  console.log(chalk.bold("Causes"));
  if (conflicts.length > 0)
    console.log(chalk.yellow(`\n${conflictSummary(conflicts)}\n`));
  if (!explanation.analysisAvailable)
    console.log("  ChangeAnalysis unavailable for this generation response");
  for (const cause of explanation.causes.slice(0, 20)) {
    console.log(`  ${cause.id}  ${cause.kind}`);
    console.log(`      ${cause.subject}`);
    console.log(
      `      affects ${cause.affectedArtifacts.length} generated artifact${cause.affectedArtifacts.length === 1 ? "" : "s"}`,
    );
  }
  if (explanation.causes.length > 20)
    console.log(
      chalk.dim(`  ... ${explanation.causes.length - 20} more causes`),
    );
  console.log(chalk.bold("\nEffects"));
  console.log(
    `  ${explanation.counts.artifactsChanged} generated file${explanation.counts.artifactsChanged === 1 ? "" : "s"} changed`,
  );
  console.log(
    `  ${explanation.counts.symbolsChanged} generated symbol${explanation.counts.symbolsChanged === 1 ? "" : "s"} changed`,
  );
  console.log(
    `  ${explanation.counts.dependenciesChanged} generated dependenc${explanation.counts.dependenciesChanged === 1 ? "y" : "ies"} changed`,
  );
  console.log(
    `  ${explanation.counts.exportsChanged} generated export${explanation.counts.exportsChanged === 1 ? "" : "s"} changed`,
  );
  console.log(
    `  ${explanation.counts.generatedDependentsAffected} generated dependent${explanation.counts.generatedDependentsAffected === 1 ? "" : "s"} affected`,
  );
  console.log(`\nProject-owned impact\n  ${explanation.projectImpact}`);
}

async function runGenerate(options: GenerateCommandOptions): Promise<void> {
  options = await optionsWithResolvedApi(options);
  if (
    !(await ensureTrustedForCommand(options.root, {
      json: options.json,
      input: options.input,
    }))
  )
    return;
  const mode: OutputMode = options.json
    ? "json"
    : options.quiet
      ? "quiet"
      : process.stdout.isTTY && !process.env.CI
        ? "rich"
        : "plain";
  const reporter = new GenerationReporter({
    mode,
    verbose: options.verbose,
    color: options.color && process.env.NO_COLOR === undefined,
    diffMode: options.diff,
  });
  if (!options.check && !options.dryRun)
    await invalidateSuccessfulGeneration(options.root);
  const { client, request, snapshot, session } = await createWorkspaceRequest(
    options,
    true,
    reporter,
  );
  const prefetch = new CurrentContentPrefetch(snapshot.root);
  const collector = new GenerationCollector(
    liveArtifactProgress(!options.json, (artifact) => prefetch.start(artifact)),
  );
  let diagnosticCount = 0;
  let build: AuthoringBuildReference | null = null;
  let sourceBuilds: readonly SourceAuthoringBuild[] = [];
  let actions: readonly ResolvedAction[] = [];
  let generationEvidence: GenerationEvidence | null = null;
  const checkpointIR: Record<
    string,
    { content: string; format: "json" | "yaml" | "jsonl" }
  > = {};
  const started = performance.now();
  reporter.setLogPath(await prepareRunLog(snapshot.root, request.requestId));

  try {
    const prepared = await prepareRuntimeForOperation(client, snapshot, {
      yes: options.yes,
      input: options.input,
      reporter,
    });
    build = prepared.build;
    sourceBuilds = prepared.sourceBuilds;
    // Generation consumes completed authored builds; export their canonical IR first.
    if (!options.check && !options.dryRun && options.actions) {
      const usageText = snapshot.files.find(
        (file) => file.path === "dryv.yaml",
      )?.content;
      if (usageText === undefined)
        throw new Error("Dryv project entrypoint missing: dryv.yaml");
      const compiled = [
        ...(build === null
          ? []
          : [
              {
                source: build.source ?? primaryAuthoringSource(usageText),
                build,
              },
            ]),
        ...sourceBuilds,
      ];
      for (const entry of compiled)
        checkpointIR[entry.source] = {
          content: new TextDecoder().decode(
            await downloadRuntimeIr(
              options.api,
              entry.build.sessionId,
              entry.build.buildId,
              "json",
            ),
          ),
          format: "json",
        };
    }
    await client.generate(
      request,
      (event) => {
        collector.accept(event);
        if (event instanceof GenerationCompleted) {
          actions = event.actions;
          generationEvidence = event.evidence;
          reporter.generationFinished((performance.now() - started) / 1000);
        } else if (event instanceof GenerationStarted) {
          reporter.generationStarted(event.requestId);
        } else if (event instanceof GenerationDiagnostic) {
          diagnosticCount += 1;
          reporter.diagnostic(event.diagnostic);
        }
      },
      build,
      await previousGenerationEvidence(snapshot.root),
      sourceBuildRefs(sourceBuilds),
    );
    if (
      !options.check &&
      !options.dryRun &&
      options.actions &&
      generationEvidence !== null
    ) {
      const usageText = snapshot.files.find(
        (file) => file.path === "dryv.yaml",
      )?.content;
      if (usageText === undefined)
        throw new Error("Dryv project entrypoint missing: dryv.yaml");
      const usedSources = sourceNamesForPacks(
        usageText,
        evidencePackNames(generationEvidence),
      );
      for (const source of irSourcePaths(usageText).filter((source) =>
        usedSources.has(source.name),
      )) {
        const file = snapshot.files.find((file) => file.path === source.path);
        if (file)
          checkpointIR[source.name] = {
            content: file.content,
            format: source.path.endsWith(".jsonl")
              ? "jsonl"
              : source.path.endsWith(".json")
                ? "json"
                : "yaml",
          };
      }
      for (const source of Object.keys(checkpointIR)) {
        if (!usedSources.has(source)) delete checkpointIR[source];
      }
    }
  } finally {
    await closeProjectConnection(client, session, build, sourceBuilds);
  }

  const produced = collector.finish();
  let artifacts: readonly GeneratedArtifact[] = [
    ...produced,
    ...(await staleDeleteArtifacts(snapshot.root, produced)),
  ];
  if (!options.actions) actions = [];
  if (actions.length > 0) {
    const files = await applyFileActions(
      snapshot.root,
      artifacts,
      actions,
      reporter,
    );
    artifacts = files.artifacts;
    if (files.failures.some((failure) => !failure.invocation.optional))
      process.exitCode = 1;
  }
  const changes = await inspectArtifactChanges(
    snapshot.root,
    artifacts,
    prefetch,
  );
  const baselineDigests = await receiptArtifactDigests(snapshot.root);
  const conflicts = generationConflicts(
    await buildDriftFacts(snapshot.root, artifacts, baselineDigests),
  );
  reporter.changes(changes);
  const pending = changes.filter(
    (change) => change.kind !== "unchanged" && change.kind !== "skip",
  );
  const evidence = buildEvidenceSnapshot(
    request.requestId,
    artifacts,
    diagnosticCount,
    generationEvidence,
  );

  if (diagnosticCount > 0) {
    reporter.note(
      chalk.dim(`${diagnosticCount} generation diagnostic(s) reported.`),
    );
  }
  const finalActions = actions.filter(
    (action) => action.stage === "final" && action.invocations.length > 0,
  );
  const saveSuccessfulCheckpoint = async (): Promise<void> => {
    if (
      options.check ||
      options.dryRun ||
      !options.actions ||
      generationEvidence === null ||
      process.exitCode === 1 ||
      Object.keys(checkpointIR).length === 0
    )
      return;
    await recordSuccessfulGeneration({
      root: snapshot.root,
      files: snapshot.files,
      artifacts,
      packs: evidencePackNames(generationEvidence),
      ir: checkpointIR,
      selection: {
        apps: options.app ?? [],
        packs: options.pack ?? [],
        stores: options.store ?? [],
        with_dependencies: options.withDependencies ?? false,
      },
      evidence: encodeCheckpointEvidence(snapshot.root, generationEvidence),
    });
  };
  if (
    pending.length === 0 &&
    (options.check || options.dryRun || finalActions.length === 0)
  ) {
    await saveSuccessfulCheckpoint();
    reporter.verdict({
      status: "ok",
      pending: 0,
      diagnostics: diagnosticCount,
    });
    return;
  }
  if (options.check || options.dryRun) {
    const unresolvedConflicts = reportedConflicts(conflicts, options.conflicts);
    if (unresolvedConflicts.length > 0)
      reporter.note(chalk.yellow(conflictSummary(unresolvedConflicts)));
    if (!options.check)
      reporter.success("Dry run complete; no files were changed.");
    if (options.check) process.exitCode = 0;
    if (pending.length > 0) process.exitCode = 2;
    reporter.verdict({
      status: options.check ? "changes-pending" : "dry-run",
      pending: pending.length,
      conflicts: unresolvedConflicts,
      diagnostics: diagnosticCount,
    });
    return;
  }

  let conflictResolution: ConflictResolution = "block";
  try {
    conflictResolution = await selectConflictResolution(options, conflicts);
  } catch (error: unknown) {
    if (!(error instanceof PromptCancelled)) throw error;
    reporter.note(chalk.dim("No changes applied or final actions run."));
    process.exitCode = 130;
    reporter.verdict({
      status: "cancelled",
      pending: pending.length,
      conflicts,
      diagnostics: diagnosticCount,
    });
    return;
  }
  if (conflicts.length > 0 && conflictResolution === "block") {
    reporter.note(chalk.yellow(conflictSummary(conflicts)));
    process.exitCode = 4;
    reporter.verdict({
      status: "conflict",
      code: CLI_DIAGNOSTIC.managedConflict,
      pending: pending.length,
      conflicts,
      diagnostics: diagnosticCount,
    });
    return;
  }
  const conflictPaths = new Set(conflicts.map((conflict) => conflict.path));
  const applyChanges =
    conflictResolution === "keep"
      ? changes.filter((change) => !conflictPaths.has(change.artifact.path))
      : changes;
  const applyPending = applyChanges.filter(
    (change) => change.kind !== "unchanged" && change.kind !== "skip",
  );
  if (
    applyPending.length === 0 &&
    conflicts.length > 0 &&
    finalActions.length === 0
  ) {
    reporter.success("No generated files changed.");
    reporter.note(
      chalk.yellow(
        `Kept manual edits in ${conflicts.length} conflicting managed file(s).`,
      ),
    );
    reporter.verdict({
      status: "kept-conflicts",
      pending: 0,
      conflicts,
      diagnostics: diagnosticCount,
    });
    return;
  }

  let shouldApply = options.yes;
  const interaction = defaultInteractionPolicy(options);
  if (!shouldApply && interaction.canPrompt) {
    try {
      shouldApply = await confirmPrompt(
        applyPending.length > 0
          ? `Apply ${applyPending.length} generated change${applyPending.length === 1 ? "" : "s"}?`
          : `Run ${finalActions.length} final action${finalActions.length === 1 ? "" : "s"}?`,
        interaction,
      );
    } catch (error: unknown) {
      if (!(error instanceof PromptCancelled)) throw error;
      reporter.note(chalk.dim("No changes applied or final actions run."));
      if (applyPending.length > 0) process.exitCode = 130;
      reporter.verdict({
        status: "cancelled",
        pending: applyPending.length,
        conflicts,
        diagnostics: diagnosticCount,
      });
      return;
    }
  } else if (!shouldApply) {
    reporter.note(
      chalk.yellow(
        applyPending.length > 0
          ? "Non-interactive session: generated changes were not written. Use --yes to apply them."
          : "Non-interactive session: final actions were not run. Use --yes to run them.",
      ),
    );
    if (applyPending.length > 0) process.exitCode = 2;
    reporter.verdict({
      status: "not-applied",
      pending: applyPending.length,
      conflicts,
      diagnostics: diagnosticCount,
    });
    return;
  }

  if (!shouldApply) {
    reporter.note(chalk.dim("No changes applied or final actions run."));
    if (applyPending.length > 0) process.exitCode = 130;
    reporter.verdict({
      status: "cancelled",
      pending: applyPending.length,
      conflicts,
      diagnostics: diagnosticCount,
    });
    return;
  }

  if (applyPending.length > 0) {
    await writeSavedPlanBundle(
      snapshot.root,
      buildSavedPlanBundle(request.requestId, changes, evidence),
      changes,
    );
    await writeApplyJournal(
      snapshot.root,
      buildApplyJournal(request.requestId, applyPending),
      applyPending,
    );
    const applied = await applyArtifactChanges(snapshot.root, applyChanges, {
      baselineDigests,
      conflictResolution,
    });
    let previousReceipt = null;
    try {
      previousReceipt = await readLastAppliedReceipt(snapshot.root);
    } catch {
      // A first apply has no receipt to merge.
    }
    await writeLastAppliedReceipt(
      snapshot.root,
      buildLastAppliedReceipt(
        request.requestId,
        applied,
        evidence,
        undefined,
        previousReceipt,
      ),
    );
    reporter.success(
      `Applied ${applied.length} generated change${applied.length === 1 ? "" : "s"}.`,
    );
    if (conflictResolution === "keep" && conflicts.length > 0)
      reporter.note(
        chalk.yellow(
          `Kept manual edits in ${conflicts.length} conflicting managed file(s).`,
        ),
      );
  }
  // Required failures exit non-zero; the written files stay.
  const failures = await runFinalActions(snapshot.root, actions, reporter);
  if (failures.some((failure) => !failure.invocation.optional))
    process.exitCode = 1;
  if (!(conflictResolution === "keep" && conflicts.length > 0))
    await saveSuccessfulCheckpoint();
  reporter.verdict({
    status: process.exitCode === 1 ? "failed" : "applied",
    pending: applyPending.length,
    conflicts: reportedConflicts(conflicts, conflictResolution),
    diagnostics: diagnosticCount,
    actionFailures: failures.length,
  });
}

export function createProgram(): Command {
  const program = new Command();
  program.hook("preAction", (_command, action) => {
    let explicitApi: string | undefined;
    for (
      let current: Command | null = action;
      current !== null;
      current = current.parent
    ) {
      if (current.getOptionValueSource("api") === "cli") {
        explicitApi = current.getOptionValue("api") as string;
        break;
      }
    }
    activeApiExplicit =
      explicitApi !== undefined || process.env.DRYV_API_URL !== undefined;
    action.setOptionValue("apiExplicit", activeApiExplicit);
    if (explicitApi !== undefined) action.setOptionValue("api", explicitApi);
    const api = action.optsWithGlobals().api;
    if (typeof api === "string" && api !== "") _activeApiUrl = api;
    // A flag given before the subcommand (`dryv -y pack init`) or consumed by the program
    // (`dryv pack init --yes`) must still reach a subcommand that declares the same option.
    for (const name of ["yes", "json", "quiet", "input", "root"] as const) {
      if (
        program.getOptionValueSource(name) === "cli" &&
        action.options.some((option) => option.attributeName() === name)
      ) {
        action.setOptionValue(name, program.getOptionValue(name));
      }
    }
  });
  program
    .name("dryv")
    .description(
      "Dryv client — author, inspect, generate, diff, and apply project output",
    )
    .version(CLI_VERSION)
    .showHelpAfterError()
    .option("--api <url>", "Dryv API base URL", getDefaultApiUrl())
    .option("--root <path>", "project root", process.cwd())
    .option(
      "-y, --yes",
      "approve requested environment changes without prompting",
      false,
    )
    .option("--json", "print one JSON result document to stdout", false)
    .option("-q, --quiet", "only print errors and final result", false)
    .option("--no-input", "do not prompt; fail clearly when input is required")
    .action(async (options: DefaultCommandOptions) =>
      runDefaultCommand(program, options),
    );

  program
    .command("ui")
    .description("open the full-screen Dryv project interface")
    .option("--api <url>", "Dryv API base URL", getDefaultApiUrl())
    .option("--root <path>", "project root", process.cwd())
    .action(async (options: UiCommandOptions, command: Command) =>
      runUi(resolvedCommandOptions(options, command)),
    );

  program
    .command("info")
    .description(
      "show Dryv API, client-session, engine, and Template Server capabilities",
    )
    .option("--api <url>", "Dryv API base URL", getDefaultApiUrl())
    .option(
      "--root <path>",
      "project root for dryv.server.yaml resolution",
      process.cwd(),
    )
    .option("--json", "print one JSON result document to stdout", false)
    .option(
      "--no-input",
      "accepted for automation parity; info never prompts",
      false,
    )
    .action(async (options: InfoCommandOptions, command: Command) =>
      runInfo(resolvedCommandOptions(options, command)),
    );

  const context = program
    .command("context")
    .description(
      "discover the template context vocabulary served by the engine",
    );
  context
    .command("list")
    .description("list context roots and types")
    .option("--api <url>", "Dryv API base URL", getDefaultApiUrl())
    .option("--json", "print the catalog as JSON", false)
    .option(
      "--no-input",
      "accepted for automation parity; context inspection never prompts",
      false,
    )
    .action(async (options: ContextCommandOptions, command: Command) =>
      runContextList(resolvedCommandOptions(options, command)),
    );
  context
    .command("show <path>")
    .description(
      "show what one context path reads, e.g. schema.fields[].value.is.boolean",
    )
    .option("--api <url>", "Dryv API base URL", getDefaultApiUrl())
    .option("--json", "print the result as JSON", false)
    .option(
      "--no-input",
      "accepted for automation parity; context inspection never prompts",
      false,
    )
    .action(
      async (path: string, options: ContextCommandOptions, command: Command) =>
        runContextShow(path, resolvedCommandOptions(options, command)),
    );

  program
    .command("watch")
    .description(
      "watch shared project activity produced by any connected Dryv client",
    )
    .option("--api <url>", "Dryv API base URL", getDefaultApiUrl())
    .option("--root <path>", "project root", process.cwd())
    .option(
      "--system",
      "also watch API and Template Server system activity",
      false,
    )
    .option(
      "--from-now",
      "do not replay buffered activity when subscribing",
      false,
    )
    .action(async (options: WatchCommandOptions, command: Command) =>
      runWatch(resolvedCommandOptions(options, command)),
    );

  program
    .command("build")
    .description(
      "resolve authoring requirements and compile authored source into canonical Runtime IR",
    )
    .option("--api <url>", "Dryv API base URL", getDefaultApiUrl())
    .option("--root <path>", "project root", process.cwd())
    .option(
      "--yes",
      "approve requested environment changes without prompting",
      false,
    )
    .option("--json", "print one JSON result document to stdout", false)
    .option(
      "--ir-out <path>",
      "override Runtime IR output directory for this invocation",
    )
    .option(
      "--ir-name <name>",
      "override Runtime IR output base filename for this invocation",
    )
    .option(
      "--ir-format <format>",
      "Runtime IR format to write; repeat for multiple formats",
      collect,
      [] as string[],
    )
    .option(
      "--no-input",
      "do not prompt; fail rather than request environment mutation approval",
    )
    .action(async (options: BuildCommandOptions, command: Command) => {
      const resolved = resolvedCommandOptions(options, command);
      await runBuild({
        ...resolved,
        irFormat: resolved.irFormat.map(parseRuntimeIrFormat),
      });
    });

  program
    .command("init")
    .description("create an explicit dryv.yaml usage document for this project")
    .option("--root <path>", "project root", process.cwd())
    .addOption(
      new Option(
        "--author <author>",
        "authoring source: ir, typescript, or python",
      )
        .default("ir")
        .argParser(parseAuthor),
    )
    .option(
      "--author-path <path>",
      "IR file path or authored entrypoint path (defaults inside workspace.path)",
    )
    .option(
      "--pack <key=path>",
      "pack activation to add; repeatable",
      collect,
      [] as string[],
    )
    .option("--workspace-path <path>", "Dryv working folder", "dryv")
    .option(
      "--pack-source-path <path>",
      "local pack source directory (defaults inside workspace.path)",
    )
    .option(
      "--destination <path>",
      "base generated-code destination",
      "generated",
    )
    .option("--dry-run", "preview dryv.yaml without writing", false)
    .option("--no-docs", "do not seed documentation and agent resources")
    .option("-y, --yes", "write without prompting", false)
    .option("--json", "print the planned init result as JSON", false)
    .option(
      "--no-input",
      "do not prompt; fail clearly when approval is required",
    )
    .action(async (options: InitCommandOptions, command: Command) =>
      runInit(resolvedCommandOptions(options, command)),
    );

  program
    .command("docs")
    .description("show built-in guides, or write them into this project")
    .argument("[topic]", "guide topic; omit to list topics")
    .option("--root <path>", "project root", process.cwd())
    .option(
      "--write",
      "refresh working-folder documentation and root agent pointer",
      false,
    )
    .option("--json", "print the result as JSON", false)
    .action(
      async (
        topic: string | undefined,
        options: { root: string; write: boolean; json: boolean },
      ) => {
        if (options.write) {
          const result = await writeProjectDocs(options.root);
          if (options.json)
            printMachineResult("docs", "applied", { ...result });
          else
            for (const file of result.written)
              console.log(chalk.green(`✓ Wrote ${file}`));
          return;
        }
        if (topic === undefined) {
          if (options.json) {
            printMachineResult("docs", "ok", {
              topics: GUIDES.map((g) => ({ topic: g.topic, title: g.title })),
            });
            return;
          }
          console.log(chalk.bold("Dryv guides (dryv docs <topic>)"));
          for (const g of GUIDES)
            console.log(`  ${g.topic.padEnd(10)} ${g.title}`);
          return;
        }
        const guide = findGuide(topic);
        if (guide === undefined) {
          const known = GUIDES.map((g) => g.topic).join(", ");
          if (options.json)
            printMachineResult("docs", "not-found", { topic, known });
          else
            console.error(chalk.red(`Unknown topic "${topic}". Try: ${known}`));
          process.exitCode = 3;
          return;
        }
        if (options.json) printMachineResult("docs", "ok", { ...guide });
        else console.log(guide.body);
      },
    );

  program
    .command("configure")
    .description("preview and write structured dryv.yaml configuration edits")
    .option("--root <path>", "project root", process.cwd())
    .addOption(
      new Option(
        "--default-action <action>",
        "build default action: plan or generate",
      ).argParser(parseDefaultAction),
    )
    .addOption(
      new Option(
        "--cache <mode>",
        "build cache mode: reuse, refresh, or disabled",
      ).argParser(parseCacheMode),
    )
    .option("--dry-run", "preview dryv.yaml without writing", false)
    .option("-y, --yes", "write without prompting", false)
    .option("--json", "print the planned configure result as JSON", false)
    .option(
      "--no-input",
      "do not prompt; fail clearly when approval is required",
    )
    .action(async (options: ConfigureCommandOptions) => runConfigure(options));

  const action = program
    .command("action")
    .description(
      "add ready-made generation actions, such as removing unused imports",
    );
  action
    .command("list")
    .description("list the available action presets")
    .option("--json", "print as JSON", false)
    .action((options: { json: boolean }) => runActionList(options));
  action
    .command("add <preset>")
    .description(
      "add a preset to dryv.yaml and attach it to your code destinations",
    )
    .option("--root <path>", "project root", process.cwd())
    .option(
      "--destination <key>",
      "destination to attach it to; repeatable (default: all code destinations)",
      collect,
      [] as string[],
    )
    .option("--name <id>", "action id in dryv.yaml (default: the preset id)")
    .option("--dry-run", "preview dryv.yaml without writing", false)
    .option("-y, --yes", "write without prompting", false)
    .option("--json", "print the planned edit as JSON", false)
    .option("--no-input", "do not prompt", false)
    .action(
      async (
        preset: string,
        options: PackCommandOptions & { destination: string[]; name?: string },
      ) => runActionAdd(preset, options),
    );

  const pack = program
    .command("pack")
    .description("develop, discover and manage Dryv packs");
  pack
    .command("search [query]")
    .description("search the official pack catalog projection")
    .option("--root <path>", "project root", process.cwd())
    .option("--json", "print catalog entries as JSON", false)
    .option(
      "-y, --yes",
      "accepted for option consistency; has no effect",
      false,
    )
    .option("--no-input", "do not prompt", false)
    .option(
      "--dry-run",
      "accepted for option consistency; has no effect",
      false,
    )
    .action(async (query: string | undefined, options: PackCommandOptions) =>
      runPackSearch(query, options),
    );
  pack
    .command("list")
    .description("list all official packs")
    .option("--root <path>", "project root", process.cwd())
    .option("--json", "print catalog entries as JSON", false)
    .option(
      "-y, --yes",
      "accepted for option consistency; has no effect",
      false,
    )
    .option("--no-input", "do not prompt", false)
    .option(
      "--dry-run",
      "accepted for option consistency; has no effect",
      false,
    )
    .action(async (options: PackCommandOptions) => runPackSearch("", options));
  pack
    .command("info <id>")
    .description("show one catalog pack")
    .option("--root <path>", "project root", process.cwd())
    .option("--json", "print pack info as JSON", false)
    .option(
      "-y, --yes",
      "accepted for option consistency; has no effect",
      false,
    )
    .option("--no-input", "do not prompt", false)
    .option(
      "--dry-run",
      "accepted for option consistency; has no effect",
      false,
    )
    .action(async (id: string, options: PackCommandOptions) =>
      runPackInfo(id, options),
    );
  pack
    .command("add <id>")
    .description("add a catalog pack as an explicit dryv.yaml activation")
    .option(
      "--ref <ref>",
      "commit or tag to pin a new pack source (required when dryv.yaml has none)",
    )
    .option("--root <path>", "project root", process.cwd())
    .option("--activation <key>", "project activation key")
    .option("--destination <path>", "generated-code destination path")
    .option("--source-name <key>", "pack source key in dryv.yaml", "official")
    .option("--dry-run", "preview dryv.yaml without writing", false)
    .option("-y, --yes", "write without prompting", false)
    .option("--json", "print the planned edit as JSON", false)
    .option(
      "--no-input",
      "do not prompt; fail clearly when approval is required",
    )
    .action(async (id: string, options: PackCommandOptions) =>
      runPackAdd(id, options),
    );
  pack
    .command("remove <activation>")
    .description("remove a pack activation from dryv.yaml")
    .option("--root <path>", "project root", process.cwd())
    .option("--dry-run", "preview dryv.yaml without writing", false)
    .option("-y, --yes", "write without prompting", false)
    .option("--json", "print the planned edit as JSON", false)
    .option(
      "--no-input",
      "do not prompt; fail clearly when approval is required",
    )
    .action(async (activation: string, options: PackCommandOptions) =>
      runPackRemove(activation, options),
    );
  pack
    .command("update")
    .description("update an explicit pack source ref in dryv.yaml")
    .option("--root <path>", "project root", process.cwd())
    .option("--source-name <key>", "pack source key in dryv.yaml", "official")
    .option("--ref <ref>", "new source ref", "develop")
    .option("--dry-run", "preview dryv.yaml without writing", false)
    .option("-y, --yes", "write without prompting", false)
    .option("--json", "print the planned edit as JSON", false)
    .option(
      "--no-input",
      "do not prompt; fail clearly when approval is required",
    )
    .action(async (options: PackCommandOptions) => runPackUpdate(options));
  const packCatalog = pack
    .command("catalog")
    .description("inspect the official pack catalog projection");
  packCatalog
    .command("validate")
    .description("validate the local official catalog projection")
    .option("--root <path>", "project root", process.cwd())
    .option("--json", "print validation result as JSON", false)
    .option(
      "-y, --yes",
      "accepted for option consistency; has no effect",
      false,
    )
    .option("--no-input", "do not prompt", false)
    .option(
      "--dry-run",
      "accepted for option consistency; has no effect",
      false,
    )
    .action(async (options: PackCommandOptions) => runPackValidate(options));

  registerDeveloperArtifactCommands(program, pack);

  program
    .command("doctor")
    .description(
      "inspect Dryv project, API, pack catalog and execution readiness",
    )
    .option("--api <url>", "Dryv API base URL", getDefaultApiUrl())
    .option("--root <path>", "project root", process.cwd())
    .option("--json", "print the doctor report as JSON", false)
    .option("--no-input", "do not prompt; doctor is observation-only")
    .action(async (options: DoctorCommandOptions, command: Command) =>
      runDoctor(resolvedCommandOptions(options, command)),
    );

  program
    .command("clean")
    .description(
      "remove Dryv plans, journals, logs and caches stored outside the project",
    )
    .option("--root <path>", "project root", process.cwd())
    .option("--global", "clean every project and the shared cache", false)
    .option(
      "--all",
      "remove everything for the scope, ignoring retention",
      false,
    )
    .option("--dry-run", "show what would be removed", false)
    .option("--json", "print the clean report as JSON", false)
    .option("--no-input", "do not prompt; clean never prompts")
    .action(async (options: CleanCommandOptions, command: Command) =>
      runClean(resolvedCommandOptions(options, command)),
    );

  commonOptions(
    program
      .command("check [path]")
      .description("detect and validate a Dryv artifact by explicit filename")
      .addOption(
        new Option(
          "--artifact <kind>",
          "artifact kind: project, pack, author, or server",
        ).choices(["project", "pack", "server"]),
      ),
  ).action(
    async (
      target: string | undefined,
      options: CheckCommandOptions,
      command: Command,
    ) => {
      const resolved = resolvedCommandOptions(options, command);
      await runCheck(target, await optionsWithResolvedApi(resolved));
    },
  );

  const server = program
    .command("server")
    .description(
      "inspect and configure explicit Dryv API/Template Server wiring",
    );
  server
    .command("info")
    .description("show connected API, Engine and Template Server information")
    .option("--api <url>", "Dryv API base URL", getDefaultApiUrl())
    .option("--root <path>", "project root", process.cwd())
    .option("--json", "print server information as JSON", false)
    .option(
      "--no-input",
      "accepted for automation parity; server info never prompts",
      false,
    )
    .action(async (options: ServerInfoCommandOptions, command: Command) =>
      runServerInfo(resolvedCommandOptions(options, command)),
    );
  server
    .command("plugins")
    .description(
      "list live Template Server/plugin connections exposed by the API",
    )
    .option("--api <url>", "Dryv API base URL", getDefaultApiUrl())
    .option("--root <path>", "project root", process.cwd())
    .option("--json", "print Template Server information as JSON", false)
    .option(
      "--no-input",
      "accepted for automation parity; plugin inspection never prompts",
      false,
    )
    .action(async (options: ServerInfoCommandOptions, command: Command) =>
      runServerPlugins(resolvedCommandOptions(options, command)),
    );
  server
    .command("setup")
    .description("configure servers in dryv.yaml; does not deploy servers")
    .option("--root <path>", "workspace root for the manifest", process.cwd())
    .option("--output <path>", "project configuration filename", "dryv.yaml")
    .option("--name <name>", "API server manifest name", "local")
    .option("--url <url>", "Dryv API endpoint", getDefaultApiUrl())
    .option(
      "--template <name=url>",
      "Template Server endpoint; repeatable",
      collect,
      [] as string[],
    )
    .option("--dry-run", "preview the server manifest without writing", false)
    .option("-y, --yes", "write without prompting", false)
    .option("--json", "print the planned server manifest as JSON", false)
    .option(
      "--no-input",
      "do not prompt; fail clearly when approval is required",
    )
    .action(async (options: ServerSetupCommandOptions) =>
      runServerSetup(options),
    );
  server
    .command("inspect")
    .description("inspect servers in dryv.yaml without connecting")
    .option("--root <path>", "project root", process.cwd())
    .option("--json", "print server manifest facts as JSON", false)
    .option(
      "--no-input",
      "accepted for automation parity; server inspect never prompts",
      false,
    )
    .action(async (options: ServerManifestCommandOptions) =>
      runServerInspect(options),
    );
  server
    .command("validate")
    .description("validate dryv.server.yaml wiring without connecting")
    .option("--root <path>", "project root", process.cwd())
    .option("--json", "print validation result as JSON", false)
    .option(
      "--no-input",
      "accepted for automation parity; server validate never prompts",
      false,
    )
    .action(async (options: ServerManifestCommandOptions) =>
      runServerValidate(options),
    );
  server
    .command("doctor")
    .description(
      "validate dryv.server.yaml and check configured API and Template Servers",
    )
    .option("--api <url>", "Dryv API base URL", getDefaultApiUrl())
    .option("--root <path>", "project root", process.cwd())
    .option(
      "--launch",
      "launch unreachable manifest-declared local Template Server commands for this check",
      false,
    )
    .option("--json", "print server doctor result as JSON", false)
    .option(
      "--no-input",
      "do not prompt; fail if --launch requires ungranted workspace trust",
    )
    .action(async (options: ServerDoctorCommandOptions, command: Command) =>
      runServerDoctor(resolvedCommandOptions(options, command)),
    );

  const trust = program
    .command("trust")
    .description("manage local trust for project-controlled Dryv execution")
    .option("--root <path>", "project root", process.cwd())
    .option("-y, --yes", "grant trust without prompting", false)
    .option("--json", "print trust result as JSON", false)
    .option(
      "--no-input",
      "do not prompt; fail clearly when trust cannot be granted",
    )
    .action(async (options: TrustCommandOptions, command: Command) =>
      runTrustGrant(resolvedCommandOptions(options, command)),
    );
  trust
    .command("status")
    .description("show whether this workspace is locally trusted")
    .option("--root <path>", "project root", process.cwd())
    .option(
      "-y, --yes",
      "accepted for option consistency; has no effect",
      false,
    )
    .option("--json", "print trust status as JSON", false)
    .option("--no-input", "do not prompt", false)
    .action(async (options: TrustCommandOptions, command: Command) =>
      runTrustStatus(resolvedCommandOptions(options, command)),
    );
  trust
    .command("revoke")
    .description("remove local trust for this workspace")
    .option("--root <path>", "project root", process.cwd())
    .option(
      "-y, --yes",
      "accepted for option consistency; has no effect",
      false,
    )
    .option("--json", "print trust status as JSON", false)
    .option("--no-input", "do not prompt", false)
    .action(async (options: TrustCommandOptions, command: Command) =>
      runTrustRevoke(resolvedCommandOptions(options, command)),
    );

  const checkpoint = program
    .command("checkpoint")
    .description("explicitly approve or inspect durable generation baselines");
  for (const action of ["approve", "status"] as const) {
    checkpoint
      .command(action)
      .option("--root <path>", "project root", process.cwd())
      .option(
        "--app <name>",
        "application activation to approve",
        collect,
        [] as string[],
      )
      .option("--store <name>", "store to approve", collect, [] as string[])
      .option("--json", "print one JSON result", false)
      .action(async (_options: object, command: Command) => {
        const options = command.optsWithGlobals() as {
          root: string;
          app: string[];
          store: string[];
          json: boolean;
        };
        if (options.app.length && options.store.length)
          throw new Error("approve one app or store scope at a time");
        const result = await checkpointCommand(options.root, action, {
          apps: options.app,
          stores: options.store,
        });
        if (options.json)
          printMachineResult(`checkpoint.${action}`, "ok", result);
        else console.log(JSON.stringify(result, null, 2));
      });
  }

  commonOptions(
    program
      .command("validate")
      .description("prepare and validate the current Dryv project"),
  ).action(async (options: CommonCommandOptions, command: Command) =>
    runValidate(resolvedCommandOptions(options, command)),
  );

  commonOptions(
    program
      .command("plan")
      .description("prepare and show planned artifacts without writing files"),
  ).action(async (options: CommonCommandOptions, command: Command) =>
    runPlan(resolvedCommandOptions(options, command)),
  );

  commonOptions(
    program
      .command("apply <plan-id>")
      .description(
        "apply a previously saved rendered generation plan without re-rendering",
      ),
  ).action(
    async (planId: string, options: CommonCommandOptions, command: Command) =>
      runApply(planId, resolvedCommandOptions(options, command)),
  );

  program
    .command("undo")
    .description(
      "undo the most recent generated file apply when its journal is still valid",
    )
    .option("--root <path>", "project root", process.cwd())
    .option("--json", "print one JSON result document to stdout", false)
    .option(
      "--no-input",
      "accepted for automation parity; undo never prompts",
      false,
    )
    .action(async (options: LocalStateCommandOptions) => runUndo(options));

  commonOptions(
    program
      .command("status")
      .description("show generated output drift and freshness"),
  ).action(async (options: StatusCommandOptions, command: Command) =>
    runStatus(resolvedCommandOptions(options, command)),
  );

  commonOptions(
    program
      .command("why <path>")
      .description("explain one generated path from persisted evidence"),
  ).action(async (path: string, options: WhyCommandOptions, command: Command) =>
    runWhy(path, resolvedCommandOptions(options, command)),
  );

  const explain = program
    .command("explain")
    .description("explain generation evidence");
  commonOptions(
    explain
      .command("change [run-id]")
      .description("explain current or historical generated changes")
      .addOption(
        new Option(
          "--baseline <name>",
          "compare with an explicitly approved checkpoint",
        ).choices(["approved"]),
      )
      .option("--check", "exit 2 when approved changes are detected", false)
      .addOption(
        new Option("--diff <mode>", "diff output mode")
          .default("stat")
          .argParser(parseDiffMode),
      ),
  ).action(
    async (
      runId: string | undefined,
      options: StatusCommandOptions,
      command: Command,
    ) => runExplainChange(runId, resolvedCommandOptions(options, command)),
  );

  commonOptions(
    program
      .command("generate")
      .description(
        "prepare, generate, preview diffs, and optionally apply output",
      ),
  )
    .option(
      "-n, --dry-run",
      "show generated diffs but never write files",
      false,
    )
    .option(
      "--check",
      "do not write; exit with status 2 when generated output differs",
      false,
    )
    .option("--no-actions", "skip resolved file and final actions")
    .addOption(
      new Option("--diff <mode>", "diff output mode: stat, names, or full")
        .default("stat")
        .argParser(parseDiffMode),
    )
    .option("-q, --quiet", "only print errors and final result", false)
    .option("-v, --verbose", "show additional generation details", false)
    .option("--no-color", "disable ANSI color")
    .action(async (options: GenerateCommandOptions, command: Command) =>
      runGenerate(resolvedCommandOptions(options, command)),
    );

  return program;
}
