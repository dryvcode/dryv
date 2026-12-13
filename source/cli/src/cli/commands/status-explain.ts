import path from "node:path";
import chalk from "chalk";
import { CLI_DIAGNOSTIC, printMachineResult } from "#root/src/cli/machine.js";
import { explainApprovedChanges } from "#root/src/workspace/checkpoint-explain.js";
import {
  buildDriftFacts,
  type DriftFact,
  type DriftKind,
} from "#root/src/workspace/drift.js";
import { explainArtifact, explainChange } from "#root/src/workspace/explain.js";
import { desiredGenerationFacts } from "./plan-apply.ts";
import {
  type CommonCommandOptions,
  conflictSummary,
  generationConflicts,
  optionsWithResolvedApi,
  type StatusCommandOptions,
  type WhyCommandOptions,
} from "./shared.ts";
import { ensureTrustedForCommand } from "./trust.ts";

export async function driftFacts(
  options: CommonCommandOptions,
): Promise<readonly DriftFact[]> {
  const desired = await desiredGenerationFacts(options, true);
  return buildDriftFacts(
    desired.snapshot.root,
    desired.artifacts,
    desired.receiptArtifacts,
  );
}

function matches(fact: DriftFact): boolean {
  return fact.currentDigest === fact.desiredDigest;
}

export async function runStatus(options: StatusCommandOptions): Promise<void> {
  if (
    !(await ensureTrustedForCommand(options.root, {
      json: options.json,
      input: options.input,
    }))
  )
    return;
  const facts = await driftFacts(options);
  const counts = new Map<DriftKind, number>();
  for (const fact of facts) {
    // A file that already holds the generated content is current, with or without an apply record.
    const kind = matches(fact) ? "unchanged" : fact.classification;
    if (fact.ownership === "managed")
      counts.set(kind, (counts.get(kind) ?? 0) + 1);
  }
  if (options.json) {
    printMachineResult("status", "ok", { facts });
    return;
  }
  const count = (kind: DriftKind): number => counts.get(kind) ?? 0;
  const parts = [
    [count("unchanged"), "current"],
    [count("generation-change-only"), "to regenerate"],
    [count("manual-drift-only"), "edited by hand"],
    [count("manual-drift-and-generation-change"), "edited and to regenerate"],
    [count("evidence-unavailable"), "with no record yet"],
    [
      facts.filter((fact) => fact.ownership === "scaffold").length,
      "project-owned",
    ],
  ]
    .filter(([total]) => total !== 0)
    .map(([total, name]) => `${total} ${name}`)
    .join(chalk.dim(" · "));
  const stale = facts.some(
    (fact) => fact.ownership === "managed" && !matches(fact),
  );
  console.log(
    `${stale ? `${chalk.yellow("!")} stale` : `${chalk.green("✓")} current`}${parts ? ` ${chalk.dim("·")} ${parts}` : ""}`,
  );
  if (stale) console.log(`${chalk.cyan("→")} ${chalk.cyan("dryv generate")}`);
}

const DRIFT_LABELS: Partial<Record<DriftKind, string>> = {
  unchanged: "unchanged",
  "generation-change-only": "to regenerate",
  "manual-drift-only": "edited by hand",
  "manual-drift-and-generation-change": "edited and to regenerate",
  "evidence-unavailable": "no record yet",
};

export async function runWhy(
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
  const desired = await desiredGenerationFacts(options, true);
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
  if (options.verbose !== true) {
    console.log(
      `${chalk.bold(targetPath)} ${chalk.dim("·")} ${explanation.ownership} ${chalk.dim("·")} ${matches(fact) ? "up to date" : (DRIFT_LABELS[fact.classification] ?? fact.classification)}`,
    );
    for (const subject of explanation.subjects.slice(0, 5))
      console.log(`  ${"from".padEnd(6)}${subject}`);
    console.log(
      `  ${"by".padEnd(6)}${explanation.pack ?? "unavailable"} › ${explanation.template ?? "unavailable"}`,
    );
    console.log(chalk.dim("  --verbose for the artifact id and dependencies"));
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
  // Compilers report absolute paths; show them relative to the project.
  const projectPrefix = `${path.resolve(options.root)}${path.sep}`;
  for (const item of explanation.authoringProvenance.slice(0, 20))
    console.log(`  ${item.replace(projectPrefix, "")}`);
  if (explanation.authoringProvenance.length === 0)
    console.log("  unavailable");
  if (explanation.authoringProvenance.length > 20)
    console.log(
      chalk.dim(`  ... ${explanation.authoringProvenance.length - 20} more`),
    );
  console.log(`\nProject-owned references\n  ${explanation.projectImpact}`);
}

export async function runExplainChange(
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
