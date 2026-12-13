import { highlight } from "./highlight.ts";
import { isInteractive } from "./style.ts";

export const CLI_RESULT_VERSION = "dryv.cli.result/v1alpha1" as const;

export const CLI_DIAGNOSTIC = Object.freeze({
  inputRequired: "DRYV_INPUT_REQUIRED",
  argumentError: "DRYV_ARGUMENT_ERROR",
  operationFailed: "DRYV_OPERATION_FAILED",
  notFound: "DRYV_NOT_FOUND",
  trustRequired: "DRYV_TRUST_REQUIRED",
  planStale: "DRYV_PLAN_STALE",
  managedConflict: "DRYV_MANAGED_CONFLICT",
  undoStale: "DRYV_UNDO_STALE",
  configurationInvalid: "DRYV_CONFIGURATION_INVALID",
  tuiInputRequired: "DRYV_TUI_INPUT_REQUIRED",
} as const);

export type CliDiagnosticCode =
  (typeof CLI_DIAGNOSTIC)[keyof typeof CLI_DIAGNOSTIC];

export interface CliMachineResult<T> {
  readonly version: typeof CLI_RESULT_VERSION;
  readonly operation: string;
  readonly status: string;
  readonly code: CliDiagnosticCode | string | null;
  readonly result: T;
}

export function machineResult<T>(
  operation: string,
  status: string,
  result: T,
  code: CliDiagnosticCode | string | null = null,
): CliMachineResult<T> {
  return Object.freeze({
    version: CLI_RESULT_VERSION,
    operation,
    status,
    code,
    result,
  });
}

export function printMachineResult<T>(
  operation: string,
  status: string,
  result: T,
  code: CliDiagnosticCode | string | null = null,
): void {
  // process.stdout.write, not console.log: a large document must be written through the stream so
  // `flushStdio` can wait for it before the process ends.
  const text = JSON.stringify(
    machineResult(operation, status, result, code),
    null,
    2,
  );
  // Color only for a person at a terminal; pipes get the exact JSON.
  process.stdout.write(
    `${isInteractive() ? highlight(text, "result.json") : text}\n`,
  );
}
