import chalk from "chalk";
import type { Command } from "commander";
import {
  defaultInteractionPolicy,
  PromptCancelled,
  selectPrompt,
} from "#root/src/cli/interaction.js";
import { CLI_DIAGNOSTIC, printMachineResult } from "#root/src/cli/machine.js";
import { parityOperation } from "#root/src/cli/parity.js";
import {
  runTerminalUi,
  type TerminalUiAction,
  type TerminalUiSummary,
} from "#root/src/cli/ui.js";
import { currentDigest } from "#root/src/workspace/drift.js";
import { loadDryvWorkspace } from "#root/src/workspace/loader.js";
import { readLastAppliedReceipt } from "#root/src/workspace/state.js";
import { workspaceTrustStatus } from "#root/src/workspace/trust.js";
import { runDoctor } from "./doctor-clean.ts";
import { runGenerate } from "./generate.ts";
import { runInfo } from "./info.ts";
import { runPackSearch } from "./pack.ts";
import { runPlan, runValidate } from "./plan-apply.ts";
import { runServerInfo } from "./server.ts";
import type { DefaultCommandOptions, UiCommandOptions } from "./shared.ts";
import { runStatus } from "./status-explain.ts";

export async function runDefaultCommand(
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

export async function terminalUiSummary(
  root: string,
): Promise<TerminalUiSummary> {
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

export async function runUiAction(run: () => Promise<void>): Promise<void> {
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

export async function runUi(options: UiCommandOptions): Promise<void> {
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
