import { createInterface } from "node:readline";

import { CompilerError, ErrorCode } from "#/errors";
import { inspectEnvironment } from "#/execution/environment";
import type { CompileRequest, ServerMessage } from "#/protocol/contracts";
import { encodeMessage, stableJson } from "#/protocol/encoding";
import { parseClientMessage } from "#/protocol/parsing";
import { streamCompile, type CancellationToken } from "#/protocol/session";
import {
  COMPILER_VERSION,
  SUPPORTED_AUTHORING_PROTOCOLS,
  SUPPORTED_RUNTIME_IR_VERSIONS,
} from "#/version";

function emit(message: ServerMessage): void {
  process.stdout.write(`${encodeMessage(message)}\n`);
}
function valueAfter(
  args: readonly string[],
  name: string,
  fallback: string,
): string {
  const index = args.indexOf(name);
  return index < 0 ? fallback : (args[index + 1] ?? fallback);
}
function numberAfter(
  args: readonly string[],
  name: string,
  fallback: number,
): number {
  const value = Number(valueAfter(args, name, String(fallback)));
  return Number.isInteger(value) ? value : fallback;
}

async function runRequest(
  request: CompileRequest,
  token: CancellationToken,
): Promise<number> {
  const ok = await streamCompile(request, emit, token);
  return ok ? 0 : 1;
}

async function stdio(): Promise<number> {
  const rl = createInterface({ input: process.stdin, crlfDelay: Infinity });
  const token: CancellationToken = { cancelled: false };
  const onSignal = (): void => {
    token.cancelled = true;
  };
  process.once("SIGINT", onSignal);
  process.once("SIGTERM", onSignal);
  let first = true;
  let resolveFirst: ((value: string | null) => void) | undefined;
  const firstLine = new Promise<string | null>((resolve) => {
    resolveFirst = resolve;
  });
  rl.on("line", (line) => {
    if (first) {
      first = false;
      resolveFirst?.(line);
      return;
    }
    if (!line.trim()) return;
    try {
      const message = parseClientMessage(line);
      if (message.type === "cancel-request") token.cancelled = true;
    } catch {
      /* malformed cancellation cannot corrupt the active compile */
    }
  });
  rl.on("close", () => {
    if (first) {
      first = false;
      resolveFirst?.(null);
    }
  });
  const raw = await firstLine;
  if (raw === null) {
    process.stderr.write(
      "dryv-ts stdio expected a compile-request JSONL message\n",
    );
    return 2;
  }
  let request: ReturnType<typeof parseClientMessage>;
  try {
    request = parseClientMessage(raw);
  } catch (error: unknown) {
    const code =
      error instanceof CompilerError ? error.code : ErrorCode.PROTOCOL_ERROR;
    emit({
      type: "error",
      session_id: "unknown",
      code,
      message: error instanceof Error ? error.message : String(error),
    });
    return 2;
  }
  if (request.type !== "compile-request") {
    emit({
      type: "error",
      session_id: request.session_id,
      code: ErrorCode.PROTOCOL_ERROR,
      message: "first stdio message must be compile-request",
    });
    return 2;
  }
  try {
    return await runRequest(request, token);
  } finally {
    rl.close();
  }
}

async function compile(args: readonly string[]): Promise<number> {
  const entrypoint = args[0];
  if (entrypoint === undefined) {
    process.stderr.write("compile requires an entrypoint\n");
    return 2;
  }
  const request: CompileRequest = {
    type: "compile-request",
    session_id: valueAfter(args, "--session-id", "standalone"),
    entrypoint,
    protocol_versions: [
      valueAfter(args, "--protocol", SUPPORTED_AUTHORING_PROTOCOLS[0]),
    ],
    runtime_ir_versions: [
      valueAfter(args, "--runtime-ir", SUPPORTED_RUNTIME_IR_VERSIONS[0]),
    ],
    batch_size: numberAfter(args, "--batch-size", 64),
  };
  return await runRequest(request, { cancelled: false });
}

async function doctor(entrypoint: string | undefined): Promise<number> {
  if (entrypoint === undefined) {
    process.stderr.write("doctor requires an entrypoint\n");
    return 2;
  }
  const report = await inspectEnvironment(entrypoint);
  const value: Record<string, import("#/protocol/contracts").JsonValue> = {
    status: report.status,
    runtime: report.runtime,
    runtime_executable: report.runtimeExecutable,
    runtime_version: report.runtimeVersion,
    project_root: report.projectRoot,
    entrypoint: report.entrypoint,
  };
  if (report.authorVersion !== undefined)
    value.author_version = report.authorVersion;
  if (report.authorRepresentation !== undefined) {
    value.author_representation = report.authorRepresentation;
  }
  if (report.message !== undefined) value.message = report.message;
  process.stdout.write(`${stableJson(value)}\n`);
  return report.status === "READY" ? 0 : 1;
}

export async function main(
  argv: readonly string[] = process.argv.slice(2),
): Promise<number> {
  if (argv.length === 1 && argv[0] === "--version") {
    process.stdout.write(`${COMPILER_VERSION}\n`);
    return 0;
  }
  const [command, ...rest] = argv;
  if (command === "stdio") return await stdio();
  if (command === "compile") return await compile(rest);
  if (command === "doctor") return await doctor(rest[0]);
  process.stderr.write(
    "usage: dryv-ts [--version|compile <entrypoint>|stdio|doctor <entrypoint>]\n",
  );
  return 2;
}
