import { isInteractive, logo } from "#root/src/cli/style.js";
import { CLI_VERSION } from "#root/src/version.js";
import { mkdir } from "node:fs/promises";
import chalk from "chalk";
import { safeToolingPath, workspacePath } from "#root/shared/project-config.js";
import {
  confirmPrompt,
  defaultInteractionPolicy,
  PromptCancelled,
} from "#root/src/cli/interaction.js";
import { CLI_DIAGNOSTIC, printMachineResult } from "#root/src/cli/machine.js";
import { writeProjectDocs } from "#root/src/guides/project-docs.js";
import {
  applyConfigChange,
  type PackSelection,
  parsePackSelection,
  planConfigure,
  planInit,
  planStagingIgnore,
} from "#root/src/workspace/configure.js";
import type { ConfigureCommandOptions, InitCommandOptions } from "./shared.ts";

export function printConfigPreview(
  title: string,
  pathValue: string,
  content: string,
): void {
  console.log(chalk.bold(title));
  console.log(chalk.dim(`  ${pathValue}`));
  console.log("");
  console.log(content.trimEnd());
}

export async function approveConfigChange(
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

export async function runInit(options: InitCommandOptions): Promise<void> {
  if (!options.json && isInteractive())
    console.log(`${logo(`dryv ${CLI_VERSION}`, "setting up this project")}\n`);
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

  const stagingIgnore = await planStagingIgnore(options.root, workingPath);

  if (options.dryRun) {
    if (options.json) {
      printMachineResult("init", "preview", {
        path: change.path,
        content: change.content,
        gitignore: stagingIgnore,
      });
    } else {
      printConfigPreview("Dryv init preview", change.path, change.content);
      if (stagingIgnore)
        printConfigPreview(
          "Git ignore preview",
          stagingIgnore.path,
          stagingIgnore.content,
        );
    }
    return;
  }

  if (!options.json) {
    printConfigPreview("Dryv init will write", change.path, change.content);
    if (stagingIgnore)
      printConfigPreview(
        "Git ignore update",
        stagingIgnore.path,
        stagingIgnore.content,
      );
  }
  if (!(await approveConfigChange("Initialize Dryv project files?", options))) {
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
  if (stagingIgnore) await applyConfigChange(stagingIgnore, true);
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
      gitignore: stagingIgnore?.path,
    });
  } else {
    console.log(chalk.green(`✓ Wrote ${change.path}`));
    if (stagingIgnore)
      console.log(chalk.green(`✓ Updated ${stagingIgnore.path}`));
    for (const file of docs?.written ?? [])
      console.log(chalk.green(`✓ Wrote ${file}`));
    console.log(
      chalk.dim(
        "Next: dryv docs  (built-in guides) · dryv validate · dryv plan",
      ),
    );
  }
}

export async function runConfigure(
  options: ConfigureCommandOptions,
): Promise<void> {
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
