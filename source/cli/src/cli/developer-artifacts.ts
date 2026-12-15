import path from "node:path";

import chalk from "chalk";
import type { Command } from "commander";

import { DryvApiClient } from "#root/src/api/client.js";
import {
  createPackSkeleton,
  executeLocalPackTest,
  validateLocalPack,
} from "#root/src/developer/packs.js";
import { developerDiagnostics } from "#root/src/diagnostics/developer.js";
import { satisfiesVersion } from "#root/src/environment/local.js";
import { which } from "#root/src/platform/process.js";
import { trustRequiredResult } from "#root/src/workspace/trust.js";
import { DEFAULT_API_URL } from "./defaults.ts";
import {
  confirmPrompt,
  defaultInteractionPolicy,
  PromptCancelled,
} from "./interaction.ts";
import { CLI_DIAGNOSTIC, printMachineResult } from "./machine.ts";
import { printDeveloperDiagnostics, printDiagnostics } from "./output.ts";
import { ensureWorkspaceTrust } from "./trust-gate.ts";

interface DeveloperOptions {
  readonly api: string;
  readonly json: boolean;
  readonly yes: boolean;
  readonly input: boolean;
}

interface PackInitOptions extends DeveloperOptions {
  readonly key?: string;
  readonly title?: string;
  readonly version: string;
  readonly layout: string;
  readonly source: string;
  readonly renderer?: string;
  readonly rendererVersion?: string;
  readonly extension: readonly string[];
  readonly starterSubject?: string;
}

interface PackTestOptions extends DeveloperOptions {
  readonly actions: boolean;
}

function collect(value: string, previous: string[]): string[] {
  return [...previous, value];
}

function targetPath(value: string | undefined): string {
  return path.resolve(value ?? process.cwd());
}

function developerOptions(command: Command): Command {
  return command
    .option("--api <url>", "Dryv API base URL", DEFAULT_API_URL)
    .option("--json", "print one JSON result document to stdout", false)
    .option("-y, --yes", "approve requested writes without prompting", false)
    .option("--no-input", "do not prompt");
}

async function approveWrite(
  operation: string,
  description: string,
  options: DeveloperOptions,
): Promise<boolean> {
  if (options.yes) return true;
  const policy = defaultInteractionPolicy({
    input: options.input,
    yes: options.yes,
    json: options.json,
    quiet: false,
  });
  if (!policy.canPrompt) {
    if (options.json) {
      printMachineResult(
        operation,
        "input-required",
        { message: "use --yes to write non-interactively" },
        CLI_DIAGNOSTIC.inputRequired,
      );
    } else {
      console.error(
        "DRYV_INPUT_REQUIRED: use --yes to write non-interactively",
      );
    }
    process.exitCode = 2;
    return false;
  }
  try {
    const approved = await confirmPrompt(description, policy);
    if (!approved) {
      process.exitCode = 130;
      return false;
    }
    return true;
  } catch (error: unknown) {
    if (error instanceof PromptCancelled) {
      process.exitCode = 130;
      return false;
    }
    throw error;
  }
}

async function ensureExecutionTrust(
  operation: string,
  root: string,
  options: DeveloperOptions,
): Promise<boolean> {
  const policy = defaultInteractionPolicy({
    input: options.input,
    yes: false,
    json: options.json,
    quiet: false,
  });
  try {
    const result = await ensureWorkspaceTrust(root, policy, async (status) => {
      console.log(
        chalk.bold(
          "Dryv needs permission to execute developer-controlled processes.",
        ),
      );
      console.log(chalk.dim(`  workspace ${status.canonicalPath}`));
      return await confirmPrompt("Trust this workspace and continue?", policy);
    });
    if (result.status === "trusted") return true;
    if (result.status === "declined") {
      process.exitCode = 2;
      return false;
    }
    if (options.json) {
      printMachineResult(
        operation,
        "trust-required",
        trustRequiredResult(result.trust),
        CLI_DIAGNOSTIC.trustRequired,
      );
    } else {
      console.error(
        "DRYV_TRUST_REQUIRED: trust this workspace before executing developer processes",
      );
    }
    process.exitCode = 2;
    return false;
  } catch (error: unknown) {
    if (error instanceof PromptCancelled) {
      process.exitCode = 130;
      return false;
    }
    throw error;
  }
}

function parsePackLayout(value: string): "inject" | "unit" {
  if (value === "inject" || value === "unit") return value;
  throw new TypeError("--layout must be inject or unit");
}

async function runPackInit(
  target: string | undefined,
  options: PackInitOptions,
): Promise<void> {
  const root = targetPath(target);
  if (
    !(await approveWrite(
      "pack.init",
      `Create Dryv pack skeleton in ${root}?`,
      options,
    ))
  )
    return;
  const result = await createPackSkeleton(root, {
    ...(options.key === undefined ? {} : { key: options.key }),
    ...(options.title === undefined ? {} : { title: options.title }),
    version: options.version,
    layout: parsePackLayout(options.layout),
    source: options.source,
    ...(options.renderer === undefined ? {} : { renderer: options.renderer }),
    ...(options.rendererVersion === undefined
      ? {}
      : { rendererVersion: options.rendererVersion }),
    extensions: options.extension,
    ...(options.starterSubject === undefined
      ? {}
      : { starterSubject: options.starterSubject }),
  });
  if (options.json) {
    printMachineResult("pack.init", "created", result);
    return;
  }
  console.log(chalk.green(`✓ Created pack ${result.key}`));
  console.log(chalk.dim(`  ${result.manifestPath}`));
}

async function runPackInspect(
  target: string | undefined,
  options: DeveloperOptions,
): Promise<void> {
  const root = targetPath(target);
  const checked = await validateLocalPack(new DryvApiClient(options.api), root);
  const result = checked.result;
  if (options.json) {
    printMachineResult(
      "pack.inspect",
      result.valid ? "ok" : "issues",
      {
        root: checked.input.root,
        byteLength: checked.input.byteLength,
        pack: result,
        developerDiagnostics: developerDiagnostics(
          "pack",
          "pack.inspect",
          result.diagnostics,
        ),
      },
      result.diagnostics[0]?.code ?? null,
    );
    return;
  }
  console.log(chalk.bold(`Dryv pack ${result.packKey ?? path.basename(root)}`));
  console.log(chalk.dim(`  root      ${checked.input.root}`));
  console.log(`  scenario  ${result.scenario}`);
  console.log(`  source    ${result.source ?? "unknown"}`);
  console.log(
    `  resources ${result.fileCount} (${result.rawFileCount} raw, ${result.renderedFileCount} rendered, ${result.ignoredFileCount} ignored) · ${result.sourceByteCount} bytes`,
  );
  for (const resource of result.resources) {
    const template =
      resource.template === null ? "global" : `template=${resource.template}`;
    const renderer =
      resource.renderer === null
        ? resource.mode
        : `${resource.mode}:${resource.renderer}`;
    console.log(
      chalk.dim(
        `    ${resource.path} → ${resource.outputPath} · ${template} · ${renderer} · ${resource.byteLength}b · ${resource.ownership}`,
      ),
    );
  }
  for (const resource of result.ignoredResources) {
    console.log(chalk.dim(`    ignored ${resource.path} · ${resource.reason}`));
  }
  for (const selection of result.selections) {
    console.log(
      `  selection ${selection.key} · ${selection.subject} ${selection.scope} · templates ${selection.templates.join(", ") || "none"} · context ${selection.contextRoots.join(", ")}`,
    );
    for (const subject of selection.subjects) {
      console.log(
        chalk.dim(
          `    ${subject.matched ? "✓" : "✗"} ${subject.ref}${subject.failedPredicate === null ? "" : ` · failed ${subject.failedPredicate}`}`,
        ),
      );
    }
  }
  console.log(`  planned   ${result.plannedArtifactCount} artifact(s)`);
  console.log(
    `  renderers ${result.plugins.length === 0 ? "none" : result.plugins.map((item) => `${item.name}${item.version ? `@${item.version}` : ""}`).join(", ")}`,
  );
  console.log(
    `  actions   ${result.executables.length === 0 ? "none" : result.executables.join(", ")}`,
  );
  if (result.diagnostics.length > 0) {
    console.log();
    printDiagnostics(result.diagnostics);
  }
}

async function runPackValidateDeveloper(
  target: string | undefined,
  options: DeveloperOptions,
): Promise<void> {
  const root = targetPath(target);
  const checked = await validateLocalPack(new DryvApiClient(options.api), root);
  const result = checked.result;
  if (options.json) {
    printMachineResult(
      "pack.validate",
      result.valid ? "valid" : "invalid",
      {
        root: checked.input.root,
        pack: result,
        developerDiagnostics: developerDiagnostics(
          "pack",
          "pack.validate",
          result.diagnostics,
        ),
      },
      result.valid
        ? null
        : (result.diagnostics[0]?.code ?? CLI_DIAGNOSTIC.configurationInvalid),
    );
  } else if (result.valid) {
    console.log(
      chalk.green(
        `✓ Pack valid against canonical scenario ${result.scenario}.`,
      ),
    );
    console.log(
      chalk.dim(
        `  ${result.plannedArtifactCount} planned artifact(s), ${result.fileCount} resource(s)`,
      ),
    );
  } else {
    printDiagnostics(result.diagnostics);
  }
  if (!result.valid) process.exitCode = 1;
}

async function runPackDoctor(
  target: string | undefined,
  options: DeveloperOptions,
): Promise<void> {
  const root = targetPath(target);
  const client = new DryvApiClient(options.api);
  const checked = await validateLocalPack(client, root);
  const issues: { code: string; message: string }[] = [];
  if (!checked.result.valid) {
    issues.push(
      ...checked.result.diagnostics.map((item) => ({
        code: item.code,
        message: item.message,
      })),
    );
  }

  let servers: Awaited<ReturnType<DryvApiClient["info"]>>["templateServers"] =
    [];
  try {
    servers = (await client.info()).templateServers;
  } catch (error: unknown) {
    issues.push({
      code: "pack.doctor.api_unavailable",
      message: error instanceof Error ? error.message : String(error),
    });
  }

  for (const plugin of checked.result.plugins) {
    const server = servers.find((item) => item.name === plugin.name);
    if (server === undefined) {
      issues.push({
        code: "pack.renderer.unavailable",
        message: `required Template Server ${plugin.name} is not connected`,
      });
      continue;
    }
    if (!server.ready) {
      issues.push({
        code: "pack.renderer.not_ready",
        message: `Template Server ${plugin.name} is connected but not ready`,
      });
    }
    if (
      plugin.version !== null &&
      !satisfiesVersion(server.version, plugin.version)
    ) {
      issues.push({
        code: "pack.renderer.version_mismatch",
        message: `Template Server ${plugin.name} reports ${server.version}; pack requires ${plugin.version}`,
      });
    }
  }

  for (const executable of checked.result.executables) {
    if (which(executable, { cwd: checked.input.root }) === null) {
      issues.push({
        code: "pack.action.executable_unavailable",
        message: `pack action executable is unavailable: ${executable}`,
      });
    }
  }

  const payload = {
    root: checked.input.root,
    pack: checked.result,
    templateServers: servers,
    issues,
    developerDiagnostics: developerDiagnostics("pack", "pack.doctor", issues),
  };
  if (options.json) {
    printMachineResult(
      "pack.doctor",
      issues.length === 0 ? "ready" : "issues",
      payload,
    );
  } else {
    console.log(
      chalk.bold(
        `Pack doctor · ${checked.result.packKey ?? path.basename(root)}`,
      ),
    );
    if (issues.length === 0) {
      console.log(chalk.green("✓ Pack runtime is ready."));
    } else {
      printDeveloperDiagnostics(
        developerDiagnostics("pack", "pack.doctor", issues),
      );
    }
  }
  if (issues.length > 0) process.exitCode = 1;
}

async function runPackTest(
  target: string | undefined,
  options: PackTestOptions,
): Promise<void> {
  const root = targetPath(target);
  if (
    options.actions &&
    !(await ensureExecutionTrust("pack.test", root, options))
  )
    return;
  const executed = await executeLocalPackTest(
    new DryvApiClient(options.api),
    root,
    {
      actions: options.actions,
      ...(options.json
        ? {
            reporter: {
              actionStarted: () => {},
              actionSucceeded: () => {},
              actionFailed: () => {},
            },
          }
        : {}),
    },
  );
  const valid = executed.result.valid && executed.actionFailures.length === 0;
  const payload = {
    root: executed.input.root,
    scenario: executed.result.scenario,
    outputRoot: executed.outputRoot,
    generatedArtifactCount: executed.result.generatedArtifactCount,
    resolvedActionCount: executed.result.resolvedActionCount,
    actionsExecuted: options.actions,
    actionFailures: executed.actionFailures,
    diagnostics: executed.result.diagnostics,
    developerDiagnostics: developerDiagnostics("pack", "pack.test", [
      ...executed.result.diagnostics,
      ...executed.actionFailures.map((message) => ({
        code: "pack.action.failed",
        message,
        layer: "runtime" as const,
      })),
    ]),
  };
  if (options.json) {
    printMachineResult(
      "pack.test",
      valid ? "passed" : "failed",
      payload,
      valid
        ? null
        : (executed.result.diagnostics[0]?.code ??
            CLI_DIAGNOSTIC.operationFailed),
    );
  } else if (valid) {
    console.log(
      chalk.green(
        `✓ Pack test passed for canonical scenario ${executed.result.scenario}.`,
      ),
    );
    console.log(chalk.dim(`  output ${executed.outputRoot}`));
    console.log(
      chalk.dim(
        `  ${executed.result.generatedArtifactCount} artifact(s), ${executed.result.resolvedActionCount} resolved action(s)`,
      ),
    );
  } else {
    printDiagnostics(executed.result.diagnostics);
    for (const failure of executed.actionFailures)
      console.log(chalk.red(`✖ ${failure}`));
    console.log(chalk.dim(`  isolated output ${executed.outputRoot}`));
  }
  if (!valid) process.exitCode = 1;
}

export function registerDeveloperArtifactCommands(
  _program: Command,
  pack: Command,
): void {
  developerOptions(
    pack
      .command("init [path]")
      .description("create a minimal dryv.pack.yaml and pack filesystem")
      .option(
        "--key <key>",
        "pack key; defaults from the target directory name",
      )
      .option("--title <title>", "pack title; defaults to the key")
      .option("--version <version>", "pack version", "0.0.1")
      .option("--layout <layout>", "pack layout: inject or unit", "inject")
      .option("--source <path>", "pack source directory", "templates")
      .option("--renderer <name>", "required Template Server/provider name")
      .option(
        "--renderer-version <version>",
        "required renderer version or compatible constraint",
      )
      .option(
        "--extension <suffix>",
        "renderer-owned terminal extension; repeatable",
        collect,
        [] as string[],
      )
      .option(
        "--starter-subject <subject>",
        "optional neutral starter selection subject",
      ),
  ).action(async (target: string | undefined, options: PackInitOptions) =>
    runPackInit(target, options),
  );

  developerOptions(
    pack
      .command("inspect [path]")
      .description("inspect one local pack using Engine-validated facts"),
  ).action(async (target: string | undefined, options: DeveloperOptions) =>
    runPackInspect(target, options),
  );

  developerOptions(
    pack
      .command("validate [path]")
      .description(
        "validate one local pack against filesystem and Engine semantics",
      ),
  ).action(async (target: string | undefined, options: DeveloperOptions) =>
    runPackValidateDeveloper(target, options),
  );

  developerOptions(
    pack
      .command("doctor [path]")
      .description("check local pack renderer and action runtime readiness"),
  ).action(async (target: string | undefined, options: DeveloperOptions) =>
    runPackDoctor(target, options),
  );

  developerOptions(
    pack
      .command("test [path]")
      .description(
        "run a local pack against Engine-owned canonical IR in an isolated temp workspace",
      )
      .option("--no-actions", "skip Engine-resolved file and final actions"),
  ).action(async (target: string | undefined, options: PackTestOptions) =>
    runPackTest(target, options),
  );
}
