import chalk from "chalk";
import { CLI_DIAGNOSTIC, printMachineResult } from "#root/src/cli/machine.js";
import {
  catalogEntry,
  loadPackCatalog,
  type PackCatalogEntry,
  searchPackCatalog,
} from "#root/src/resources/catalog.js";
import {
  ACTION_PRESETS,
  planActionAdd,
} from "#root/src/workspace/action-presets.js";
import {
  applyConfigChange,
  planPackAdd,
  planPackRemove,
  planPackUpdate,
} from "#root/src/workspace/configure.js";
import { approveConfigChange, printConfigPreview } from "./init-configure.ts";
import type { PackCommandOptions } from "./shared.ts";

export function printPackEntry(entry: PackCatalogEntry): void {
  console.log(`${chalk.bold(entry.id)} ${chalk.dim(entry.version)}`);
  console.log(`  ${entry.title}`);
  if (entry.summary !== "") console.log(`  ${chalk.dim(entry.summary)}`);
  const tags = [...entry.languages, ...entry.frameworks, ...entry.tags];
  if (tags.length > 0) console.log(`  ${chalk.dim(tags.join(", "))}`);
}

/** The pack catalogue comes from a packs checkout; see resources/catalog.ts for how it is located. */
export async function loadCatalog(
  projectRoot: string = process.cwd(),
): Promise<readonly PackCatalogEntry[]> {
  return await loadPackCatalog(undefined, projectRoot);
}

export async function catalogForCommand(
  query = "",
  projectRoot?: string,
): Promise<readonly PackCatalogEntry[]> {
  return searchPackCatalog(await loadCatalog(projectRoot), query);
}

export async function runPackSearch(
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

export async function runPackInfo(
  id: string,
  options: PackCommandOptions,
): Promise<void> {
  const entry = catalogEntry(await loadCatalog(options.root), id);
  if (options.json) {
    printMachineResult("pack.info", "ok", { entry });
    return;
  }
  printPackEntry(entry);
  if (entry.lifecycle) console.log(`  lifecycle: ${entry.lifecycle}`);
  if (entry.engine) console.log(`  supported Engine versions: ${entry.engine}`);
  if (entry.deprecation) console.log(`  deprecation: ${entry.deprecation}`);
  if (entry.replacement) console.log(`  replacement: ${entry.replacement}`);
  console.log(`  source: ${entry.repository}`);
  console.log(`  path:   ${entry.root}/${entry.id}`);
}

export async function previewAndMaybeApplyPackChange(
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

export async function runPackAdd(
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

export async function runActionAdd(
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

export function runActionList(options: { readonly json: boolean }): void {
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

export async function runPackRemove(
  activation: string,
  options: PackCommandOptions,
): Promise<void> {
  await previewAndMaybeApplyPackChange(
    "Dryv pack remove",
    await planPackRemove(options.root, activation),
    options,
  );
}

export async function runPackUpdate(
  options: PackCommandOptions,
): Promise<void> {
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

export async function runPackValidate(
  options: PackCommandOptions,
): Promise<void> {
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
