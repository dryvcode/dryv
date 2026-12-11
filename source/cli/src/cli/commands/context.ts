import chalk from "chalk";
import { printMachineResult } from "#root/src/cli/machine.js";
import type { ContextFieldInfo } from "#root/src/contracts/context.js";
import { apiClient } from "./shared.ts";

export interface ContextCommandOptions {
  readonly api: string;
  readonly json: boolean;
}

export function describeField(field: ContextFieldInfo): string {
  const shape =
    field.cardinality === "collection" ? `${field.name}[]` : field.name;
  const targets =
    field.targets.length > 0 ? ` → ${field.targets.join(" | ")}` : "";
  return `${shape}${targets} ${chalk.dim(`(${field.cardinality}, ${field.source}/${field.provider})`)}`;
}

export async function runContextList(
  options: ContextCommandOptions,
): Promise<void> {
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

export async function runContextShow(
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
