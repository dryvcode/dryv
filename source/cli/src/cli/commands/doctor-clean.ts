import chalk from "chalk";
import { printMachineResult } from "#root/src/cli/machine.js";
import {
  buildDoctorReport,
  type DoctorIssue,
} from "#root/src/workspace/doctor.js";
import { cleanStorage } from "#root/src/workspace/storage.js";
import {
  apiClient,
  type DoctorCommandOptions,
  optionsWithResolvedApi,
} from "./shared.ts";

export function doctorMarker(issue: DoctorIssue): string {
  if (issue.severity === "error") return chalk.red("✖");
  if (issue.severity === "warning") return chalk.yellow("!");
  return chalk.green("✓");
}

export async function runDoctor(options: DoctorCommandOptions): Promise<void> {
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

export interface CleanCommandOptions {
  readonly root: string;
  readonly all: boolean;
  readonly global: boolean;
  readonly dryRun: boolean;
  readonly json: boolean;
}

export function formatBytes(bytes: number): string {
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

export async function runClean(options: CleanCommandOptions): Promise<void> {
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
