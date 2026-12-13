import chalk from "chalk";
import type { AuthoringBuildReference } from "#root/src/api/client.js";
import {
  prepareRuntimeForOperation,
  type SourceAuthoringBuild,
} from "#root/src/authoring/build.js";
import { downloadRuntimeIr } from "#root/src/authoring/ir-output.js";
import {
  applyPrompt,
  defaultInteractionPolicy,
  PromptCancelled,
} from "#root/src/cli/interaction.js";
import { CLI_DIAGNOSTIC } from "#root/src/cli/machine.js";
import {
  GenerationReporter,
  liveArtifactProgress,
  type OutputMode,
  reportedConflicts,
} from "#root/src/cli/reporting/generation.js";
import {
  GenerationCompleted,
  GenerationDiagnostic,
  type GenerationEvidence,
  GenerationStarted,
  type ResolvedAction,
} from "#root/src/contracts/api.js";
import type { GeneratedArtifact } from "#root/src/contracts/foundation.js";
import {
  applyFileActions,
  runFinalActions,
} from "#root/src/workspace/actions.js";
import {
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
  irSourcePaths,
  primaryAuthoringSource,
  recordSuccessfulGeneration,
  sourceNamesForPacks,
} from "#root/src/workspace/checkpoint-generation.js";
import { buildDriftFacts } from "#root/src/workspace/drift.js";
import { staleDeleteArtifacts } from "#root/src/workspace/stale.js";
import {
  buildApplyJournal,
  buildEvidenceSnapshot,
  buildLastAppliedReceipt,
  buildSavedPlanBundle,
  prepareRunLog,
  readLastAppliedReceipt,
  writeApplyJournal,
  writeLastAppliedReceipt,
  writeSavedPlanBundle,
} from "#root/src/workspace/state.js";
import {
  closeProjectConnection,
  conflictSummary,
  createWorkspaceRequest,
  type GenerateCommandOptions,
  generationConflicts,
  optionsWithResolvedApi,
  previousGenerationEvidence,
  receiptArtifactDigests,
  selectConflictResolution,
  sourceBuildRefs,
} from "./shared.ts";
import { ensureTrustedForCommand } from "./trust.ts";

export async function runGenerate(
  options: GenerateCommandOptions,
): Promise<void> {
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
    root: options.root,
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
      // Enter applies only when nothing is deleted and no hand edit is involved.
      shouldApply = await applyPrompt(
        applyPending.length > 0
          ? `Apply ${applyPending.length} generated change${applyPending.length === 1 ? "" : "s"}?`
          : `Run ${finalActions.length} final action${finalActions.length === 1 ? "" : "s"}?`,
        interaction,
        conflicts.length === 0 &&
          applyPending.every((change) => change.kind !== "delete"),
        applyPending.length > 0
          ? () => reporter.showDiff(applyChanges)
          : null,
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
    status:
      process.exitCode === 1
        ? "failed"
        : applyPending.length > 0
          ? "applied"
          : "ok",
    pending: applyPending.length,
    conflicts: reportedConflicts(conflicts, conflictResolution),
    diagnostics: diagnosticCount,
    actionFailures: failures.length,
  });
}
