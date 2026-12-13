import chalk from "chalk";

import type {
  Diagnostic,
  DiagnosticSeverity,
} from "#root/src/contracts/foundation.js";
import type { DeveloperDiagnostic } from "#root/src/diagnostics/developer.js";
import type { WorkspaceSnapshot } from "#root/src/workspace/loader.js";
import { clearStatus } from "./style.ts";

function diagnosticColor(
  severity: DiagnosticSeverity,
): (value: string) => string {
  if (severity === "error") return chalk.red;
  if (severity === "warning") return chalk.yellow;
  return chalk.blue;
}

export function printDiagnostic(diagnostic: Diagnostic): void {
  const color = diagnosticColor(diagnostic.severity);
  const location = diagnostic.location
    ? ` ${chalk.dim(`${diagnostic.location.path}${diagnostic.location.line ? `:${diagnostic.location.line}${diagnostic.location.column ? `:${diagnostic.location.column}` : ""}` : ""}`)}`
    : "";
  console.log(
    `${color(diagnostic.severity.toUpperCase())} ${chalk.bold(diagnostic.code)}${location}`,
  );
  console.log(`  ${diagnostic.message} ${chalk.dim(`(${diagnostic.source})`)}`);
}

export function printDiagnostics(diagnostics: readonly Diagnostic[]): void {
  for (const diagnostic of diagnostics) printDiagnostic(diagnostic);
}

export function printDeveloperDiagnostic(
  diagnostic: DeveloperDiagnostic,
): void {
  const header = [
    diagnostic.artifact,
    diagnostic.workflow,
    diagnostic.layer,
  ].join(" · ");
  const location =
    diagnostic.sourcePath === null
      ? ""
      : ` ${chalk.dim(`${diagnostic.sourcePath}${diagnostic.sourceLocation?.line ? `:${diagnostic.sourceLocation.line}${diagnostic.sourceLocation.column ? `:${diagnostic.sourceLocation.column}` : ""}` : ""}`)}`;
  const prefix =
    diagnostic.layer === "runtime" ? chalk.yellow("!") : chalk.red("✖");
  console.log(
    `${prefix} ${chalk.bold(diagnostic.code)} ${chalk.dim(`[${header}]`)}${location}`,
  );
  console.log(`  ${diagnostic.message}`);
  if (diagnostic.relatedResource !== null) {
    console.log(chalk.dim(`  related ${diagnostic.relatedResource}`));
  }
  if (diagnostic.remediation !== null) {
    console.log(
      chalk.dim(
        `  fix ${diagnostic.remediation.id}: ${diagnostic.remediation.command.join(" ")}`,
      ),
    );
  }
}

export function printDeveloperDiagnostics(
  diagnostics: readonly DeveloperDiagnostic[],
): void {
  for (const diagnostic of diagnostics) printDeveloperDiagnostic(diagnostic);
}

export function printWorkspaceSummary(snapshot: WorkspaceSnapshot): void {
  if (!process.argv.includes("--verbose")) return;
  const mb = snapshot.byteLength / (1024 * 1024);
  console.log(
    chalk.dim(
      `Loaded ${snapshot.files.length} text files (${mb.toFixed(2)} MiB) from ${snapshot.source}.`,
    ),
  );
  if (snapshot.skipped.length > 0) {
    console.log(
      chalk.dim(
        `Skipped ${snapshot.skipped.length} non-text/unsupported files. Use ignore in dryv.yaml to control workspace upload.`,
      ),
    );
  }
}

export function printFatalError(error: unknown): void {
  const message = error instanceof Error ? error.message : String(error);
  clearStatus();
  const invalid = error instanceof Error && error.name === "YAMLParseError";
  console.error(
    `${chalk.red("✖")} ${invalid ? "invalid YAML: " : ""}${message.trimEnd()}`,
  );
}

export function printSuccess(message: string): void {
  console.log(`${chalk.green("✓")} ${message}`);
}
