import { readFile } from "node:fs/promises";
import path from "node:path";
import chalk from "chalk";
import type { Command } from "commander";
import {
  defaultInteractionPolicy,
  PromptCancelled,
  readKey,
} from "#root/src/cli/interaction.js";
import { CLI_DIAGNOSTIC, printMachineResult } from "#root/src/cli/machine.js";
import { parityOperation } from "#root/src/cli/parity.js";
import { logo, plural } from "#root/src/cli/style.js";
import {
  runTerminalUi,
  type TerminalUiAction,
  type TerminalUiSummary,
} from "#root/src/cli/ui.js";
import { currentDigest } from "#root/src/workspace/drift.js";
import { CLI_VERSION } from "#root/src/version.js";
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

  const summary = await terminalUiSummary(options.root);
  console.log(
    logo(`dryv ${CLI_VERSION}`, await projectLabel(options.root)),
  );
  console.log("");
  const row = (name: string, value: string): void =>
    console.log(` ${chalk.dim(name.padEnd(9))}${value}`);
  row(
    "project",
    summary.project === "ready"
      ? chalk.green("ready")
      : `${chalk.yellow("not ready")} ${chalk.dim("· dryv init")}`,
  );
  row("trust", summary.trusted ? "trusted" : chalk.yellow("not trusted"));
  if (summary.pending !== undefined)
    row(
      "output",
      `${plural(summary.pending, "file")}, ${summary.drift ? chalk.yellow(`${summary.drift} edited since apply`) : chalk.green("unchanged since apply")}`,
    );

  const common = {
    api: options.api,
    root: options.root,
    maxFileSizeMb: 5,
    exclude: [] as string[],
    yes: options.yes,
    input: options.input,
    json: false,
  };
  const generate = (dryRun: boolean, diff: "stat" | "full"): Promise<void> =>
    runGenerate({
      ...common,
      dryRun,
      check: false,
      actions: true,
      quiet: false,
      verbose: false,
      color: true,
      diff,
    });
  const key = (letter: string, name: string): string =>
    `${chalk.cyan(letter)} ${name}`;
  console.log(
    `\n ${[key("g", "generate"), key("d", "diff"), key("s", "status"), key("?", "help"), key("q", "quit")].join("  ")}`,
  );
  try {
    while (true) {
      const answer = await readKey();
      if (answer === "g") await generate(false, "stat");
      else if (answer === "d") await generate(true, "full");
      else if (answer === "s") await runStatus(common);
      else if (answer === "?") console.log(program.helpInformation());
      else if (answer !== "q") continue;
      return;
    }
  } catch (error: unknown) {
    if (!(error instanceof PromptCancelled)) throw error;
    process.exitCode = 130;
  }
}

/** Folder name and git branch, read from disk so the home screen never waits on anything. */
async function projectLabel(root: string): Promise<string> {
  const name = path.basename(path.resolve(root));
  try {
    const head = await readFile(path.join(root, ".git", "HEAD"), "utf8");
    const branch = head.trim().replace(/^ref: refs\/heads\//, "");
    return `${name} · ${branch.slice(0, 40)}`;
  } catch {
    return name;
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
