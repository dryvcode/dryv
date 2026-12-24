import chalk from "chalk";
import type { AuthoringBuildReference } from "#root/src/api/client.js";
import {
  prepareRuntimeForOperation,
  type SourceAuthoringBuild,
} from "#root/src/authoring/build.js";
import { PromptCancelled } from "#root/src/cli/interaction.js";
import { CLI_DIAGNOSTIC, printMachineResult } from "#root/src/cli/machine.js";
import {
  printDiagnostic,
  printDiagnostics,
  printSuccess,
} from "#root/src/cli/output.js";
import {
  liveArtifactProgress,
  reportedConflicts,
} from "#root/src/cli/reporting/generation.js";
import { clearStatus, showStatus } from "#root/src/cli/style.js";
import {
  type ChangeAnalysis,
  GenerationCompleted,
  GenerationDiagnostic,
  type GenerationEvidence,
  type ResolvedAction,
} from "#root/src/contracts/api.js";
import { GeneratedArtifact } from "#root/src/contracts/foundation.js";
import { developerDiagnostics } from "#root/src/diagnostics/developer.js";
import type { ActionReporter } from "#root/src/workspace/actions.js";
import { applyFileActions } from "#root/src/workspace/actions.js";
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
import {
  invalidateSuccessfulGeneration,
  recordSuccessfulGeneration,
} from "#root/src/workspace/checkpoint-generation.js";
import { buildDriftFacts, currentDigest } from "#root/src/workspace/drift.js";
import type { WorkspaceSnapshot } from "#root/src/workspace/loader.js";
import { staleDeleteArtifacts } from "#root/src/workspace/stale.js";
import {
  inspectStarters,
  saveProposals,
  selectStarters,
} from "#root/src/workspace/starters.js";
import {
  buildApplyJournal,
  buildEvidenceSnapshot,
  buildLastAppliedReceipt,
  buildSavedPlanBundle,
  clearPendingApply,
  contentDigest,
  interruptedApply,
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
import {
  type CheckpointIR,
  compiledCheckpointIR,
  usedCheckpointIR,
} from "./checkpoint-ir.ts";
import {
  type CommonCommandOptions,
  closeProjectConnection,
  conflictSummary,
  createWorkspaceRequest,
  generationConflicts,
  type LocalStateCommandOptions,
  optionsWithResolvedApi,
  preparationOptions,
  previousGenerationEvidence,
  receiptArtifactDigests,
  selectConflictResolution,
  sourceBuildRefs,
} from "./shared.ts";
import { ensureTrustedForCommand } from "./trust.ts";

export async function runValidate(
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

export async function runPlan(
  options: CommonCommandOptions & { coverage?: boolean },
): Promise<void> {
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
    if (options.coverage) {
      const plan = await client.plan(
        request,
        build,
        sourceBuildRefs(sourceBuilds),
      );
      if (options.json) {
        printMachineResult(
          "plan",
          plan.success ? "ok" : "invalid",
          {
            deliveries: plan.deliveries,
            diagnostics: plan.diagnostics,
          },
          plan.success ? null : CLI_DIAGNOSTIC.configurationInvalid,
        );
      } else {
        printDiagnostics(plan.diagnostics);
        if (plan.success && !plan.deliveries.length)
          console.log("No production execution owners selected.");
        for (const delivery of plan.deliveries) {
          console.log(
            delivery.source,
            delivery.application,
            delivery.required.length,
            "required",
          );
          for (const row of delivery.responsibilities) {
            console.log(
              " ",
              row.facet,
              row.operation,
              row.role,
              row.owner,
              row.mode,
              row.obligations.join(", "),
            );
          }
          for (const ref of delivery.excluded) console.log("  excluded", ref);
        }
      }
      if (!plan.success) process.exitCode = 1;
      return;
    }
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
  const proposed = collector.finish();
  const baselineDigests = await receiptArtifactDigests(snapshot.root);
  const produced = await selectStarters(
    snapshot.root,
    proposed,
    baselineDigests,
  );
  const proposals = proposed
    .filter((item) => item.ownership === "scaffold")
    .map((item) => item.path);
  if (!options.json && proposals.length)
    console.log(
      "Saved plans exclude starters. Use generate --starter <path> for " +
        proposals.join(", "),
    );
  const artifacts = [
    ...produced,
    ...(await staleDeleteArtifacts(snapshot.root, proposed)),
  ];
  const changes = await inspectArtifactChanges(
    snapshot.root,
    artifacts,
    prefetch,
  );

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
      proposals,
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

export function planArtifactContent(
  kind: "text" | "binary" | "delete",
  blob: Uint8Array | null,
): string | Uint8Array | null {
  if (kind === "delete") return null;
  if (blob === null)
    throw new TypeError("saved write artifact is missing its blob");
  return kind === "text" ? Buffer.from(blob).toString("utf8") : blob;
}

export async function savedPlanArtifacts(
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

export async function assertSavedPlanPreconditions(
  root: string,
  bundlePlanId: string,
): Promise<readonly ArtifactChange[]> {
  const bundle = await readSavedPlanBundle(root, bundlePlanId);
  const artifacts = await savedPlanArtifacts(root, bundlePlanId);
  await selectStarters(root, artifacts, new Map());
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

export function determinantKey(kind: string, subject: string): string {
  return `${kind}\0${subject}`;
}

export function artifactDeterminants(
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

export async function assertGenerationInputPreconditions(
  options: CommonCommandOptions,
  bundlePlanId: string,
): Promise<Awaited<ReturnType<typeof desiredGenerationFacts>>> {
  const bundle = await readSavedPlanBundle(options.root, bundlePlanId);
  const current = await desiredGenerationFacts(options, false, true);
  await inspectStarters(current.snapshot.root, current.artifacts, true, []);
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
  return current;
}

/**
 * Keeps the approval evidence `generate` keeps, when the applied workspace holds
 * the whole current generation. Apply runs no actions, so a project that has any
 * still needs `generate` before approval.
 */
async function recordAppliedCheckpoint(
  current: Awaited<ReturnType<typeof desiredGenerationFacts>>,
): Promise<void> {
  const { snapshot, evidence } = current;
  if (
    evidence === null ||
    current.actions.some((action) => action.invocations.length > 0)
  )
    return;
  const artifacts = [
    ...current.artifacts.filter((a) => a.ownership === "managed"),
    ...(await staleDeleteArtifacts(snapshot.root, current.artifacts)),
  ];
  const changes = await inspectArtifactChanges(snapshot.root, artifacts);
  if (
    changes.some(
      (change) => change.kind !== "unchanged" && change.kind !== "skip",
    )
  )
    return;
  const ir = usedCheckpointIR(snapshot, current.checkpointIR, evidence);
  if (Object.keys(ir).length === 0) return;
  await recordSuccessfulGeneration({
    root: snapshot.root,
    files: snapshot.files,
    artifacts,
    packs: evidencePackNames(evidence),
    ir,
    selection: {
      apps: [],
      packs: [],
      stores: [],
      with_dependencies: false,
    },
    evidence: encodeCheckpointEvidence(snapshot.root, evidence),
  });
}

export async function runApply(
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
  let current: Awaited<ReturnType<typeof desiredGenerationFacts>>;
  try {
    current = await assertGenerationInputPreconditions(options, planId);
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
  await saveProposals(current.snapshot.root, current.artifacts);
  if (applyPending.length === 0) {
    await recordAppliedCheckpoint(current);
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
  await invalidateSuccessfulGeneration(options.root);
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
  await recordAppliedCheckpoint(current);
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

export async function runUndo(
  options: LocalStateCommandOptions & { readonly interrupted?: boolean },
): Promise<void> {
  const receipt = options.interrupted
    ? null
    : await readLastAppliedReceipt(options.root);
  const journal =
    receipt === null
      ? await interruptedApply(options.root)
      : await readApplyJournal(options.root, receipt.runId);
  const { runId } = journal;
  const expected = new Map<string, string>();
  if (receipt) {
    if (receipt.runId !== runId)
      throw new TypeError("undo journal does not match receipt");
    for (const artifact of receipt.artifacts)
      expected.set(artifact.path, artifact.appliedDigest);
  } else {
    const plan = await readSavedPlanBundle(options.root, runId);
    if (plan.planId !== runId)
      throw new TypeError("recovery plan does not match journal");
    const byPath = new Map(plan.artifacts.map((item) => [item.path, item]));
    for (const entry of journal.entries) {
      const item = byPath.get(entry.path);
      if (
        !item ||
        item.id !== entry.id ||
        item.action !== entry.action ||
        item.expectedCurrentDigest !== entry.previousDigest ||
        expected.has(entry.path)
      )
        throw new TypeError(`inconsistent recovery plan for ${entry.path}`);
      expected.set(entry.path, item.desiredDigest);
    }
  }
  const artifacts: GeneratedArtifact[] = [];
  for (const entry of journal.entries) {
    const blob =
      entry.previousBlobDigest === null
        ? null
        : await readJournalBlob(options.root, runId, entry.previousBlobDigest);
    const content =
      entry.previousKind === "missing"
        ? null
        : entry.previousKind === "text"
          ? Buffer.from(blob ?? new Uint8Array()).toString("utf8")
          : (blob ?? new Uint8Array());
    if (contentDigest(content) !== entry.previousDigest)
      throw new TypeError(`inconsistent journal bytes for ${entry.path}`);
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
  // Check the same bytes that apply will revalidate. An interrupted run can have
  // reached either side of a write, but never authorizes a third version.
  const stale: string[] = [];
  for (const change of changes) {
    const path = change.artifact.path;
    const digest = expected.get(path);
    const actual = contentDigest(change.currentContent);
    if (
      digest === undefined ||
      (actual !== digest &&
        !(options.interrupted && change.kind === "unchanged"))
    )
      stale.push(`${path} expected ${digest}, found ${actual}`);
  }
  if (stale.length > 0) {
    const message = `cannot undo because generated files changed:\n${stale.join("\n")}`;
    if (options.json) {
      printMachineResult(
        "undo",
        "stale",
        { runId, message },
        CLI_DIAGNOSTIC.undoStale,
      );
    } else {
      console.log(chalk.red(message));
    }
    process.exitCode = 3;
    return;
  }

  const applied = await applyArtifactChanges(options.root, changes);
  if (receipt) {
    await writeLastAppliedReceipt(
      options.root,
      buildLastAppliedReceipt(
        `undo-${runId}`,
        applied,
        null,
        undefined,
        receipt,
      ),
    );
  } else {
    // Incomplete applies never advance the last successful receipt.
    await clearPendingApply(options.root);
  }
  if (options.json) {
    printMachineResult("undo", "undone", {
      runId,
      applied: applied.length,
    });
  } else {
    printSuccess(
      `Undid ${applied.length} generated change${applied.length === 1 ? "" : "s"} from ${runId}.`,
    );
  }
}

/** Comparisons format a staged copy, so only failures are worth a line. */
const COMPARISON_REPORTER: ActionReporter = {
  actionStarted: (id) => showStatus(`formatting · ${id}`),
  actionSucceeded: () => {},
  actionFailed: (id, exitCode, output) => {
    clearStatus();
    console.error(`✖ ${id} exited with ${exitCode}\n${output}`);
  },
};

export async function desiredGenerationFacts(
  options: CommonCommandOptions,
  formatted = false,
  captureCheckpoint = false,
): Promise<{
  readonly snapshot: WorkspaceSnapshot;
  readonly artifacts: readonly GeneratedArtifact[];
  readonly evidence: GenerationEvidence | null;
  readonly changeAnalysis: ChangeAnalysis | null;
  readonly evidenceUnavailable: boolean;
  readonly receiptArtifacts: Map<string, string>;
  readonly actions: readonly ResolvedAction[];
  readonly checkpointIR: CheckpointIR;
}> {
  // `status`, `why` and `explain` reach the Engine only through here, so start the temporary
  // local Engine when nothing is listening, as `plan` and `generate` do.
  options = await optionsWithResolvedApi(options);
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
  let checkpointIR: CheckpointIR = {};
  try {
    const prepared = await prepareRuntimeForOperation(
      client,
      snapshot,
      preparationOptions(options),
    );
    build = prepared.build;
    sourceBuilds = prepared.sourceBuilds;
    if (captureCheckpoint)
      checkpointIR = await compiledCheckpointIR(
        options.api,
        snapshot,
        build,
        sourceBuilds,
      );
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
    ? await applyFileActions(
        snapshot.root,
        generated,
        actions,
        COMPARISON_REPORTER,
      )
    : null;
  clearStatus();
  if (output?.failures.some((failure) => !failure.invocation.optional))
    throw new Error("file actions failed while comparing generated output");
  return {
    snapshot,
    artifacts: output?.artifacts ?? generated,
    evidence,
    changeAnalysis,
    evidenceUnavailable,
    receiptArtifacts,
    actions,
    checkpointIR,
  };
}
