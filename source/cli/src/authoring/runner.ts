import path from "node:path";
import type { DryvApiClient } from "#root/src/api/client.js";
import type {
  AuthoringCompletionWire,
  AuthoringExecutionPlanWire,
} from "#root/src/contracts/environment.js";
import {
  executableCommand,
  type ProcessHandle,
  spawnProcess,
  streamText,
} from "#root/src/platform/process.js";

export interface CompilerRunOptions {
  readonly client: DryvApiClient;
  readonly root: string;
  readonly sessionId: string;
  readonly buildId: string;
  readonly plan: AuthoringExecutionPlanWire;
  readonly batchSize?: number;
}

function resolveProjectPath(
  root: string,
  value: string,
  label: string,
): string {
  const resolvedRoot = path.resolve(root);
  const resolved = path.resolve(resolvedRoot, ...value.split("/"));
  const relative = path.relative(resolvedRoot, resolved);
  if (
    relative === ".." ||
    relative.startsWith(`..${path.sep}`) ||
    path.isAbsolute(relative)
  ) {
    throw new TypeError(`${label} escapes project root: ${value}`);
  }
  return resolved;
}

function resolveProjectEntrypoint(
  root: string,
  sourceBoundary: string,
  entrypoint: string,
): string {
  const boundary = resolveProjectPath(
    root,
    sourceBoundary,
    "authoring source boundary",
  );
  const resolved = path.resolve(boundary, ...entrypoint.split("/"));
  const relative = path.relative(boundary, resolved);
  if (
    relative === ".." ||
    relative.startsWith(`..${path.sep}`) ||
    path.isAbsolute(relative)
  ) {
    throw new TypeError(
      `authoring entrypoint escapes source boundary: ${entrypoint}`,
    );
  }
  return resolved;
}

async function* compilerFrames(
  processHandle: ProcessHandle,
  stderrPromise: Promise<string>,
  compiler: string,
): AsyncGenerator<string> {
  if (processHandle.stdout === null)
    throw new Error("authoring compiler stdout is not piped");
  const reader = processHandle.stdout.getReader();
  const decoder = new TextDecoder();
  let buffered = "";
  // An `error` frame already carries the authored failure; the Engine reports it.
  let reported = false;
  const observe = (line: string): string => {
    reported ||= line.includes('"type":"error"');
    return line;
  };
  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffered += decoder.decode(value, { stream: true });
      while (true) {
        const newline = buffered.indexOf("\n");
        if (newline < 0) break;
        const line = buffered.slice(0, newline).trim();
        buffered = buffered.slice(newline + 1);
        if (line) yield observe(line);
      }
    }
    buffered += decoder.decode();
    const tail = buffered.trim();
    if (tail) yield observe(tail);
  } finally {
    reader.releaseLock();
  }

  const exitCode = await processHandle.exited;
  if (exitCode !== 0 && !reported) {
    const stderr = (await stderrPromise).trim();
    throw new Error(
      `authoring compiler ${compiler} exited with status ${exitCode}` +
        (stderr ? `\n${stderr}` : ""),
    );
  }
}

export async function runAuthoringCompiler(
  options: CompilerRunOptions,
): Promise<AuthoringCompletionWire> {
  const entrypoint = resolveProjectEntrypoint(
    options.root,
    options.plan.sourceBoundary,
    options.plan.entrypoint,
  );
  const processHandle = spawnProcess(
    executableCommand(options.plan.compilerExecutable, ["stdio"]),
    {
      cwd: options.root,
      stdin: "pipe",
      stdout: "pipe",
      stderr: "pipe",
      env: process.env,
    },
  );
  const stderrPromise = streamText(processHandle.stderr);
  // A compiler that can't start (for example ENOENT) surfaces through `exited`; keep it from
  // becoming an unhandled rejection before the frame reader awaits it.
  processHandle.exited.catch(() => undefined);

  const request = JSON.stringify({
    type: "compile-request",
    session_id: options.sessionId,
    entrypoint,
    protocol_versions: [options.plan.authoringProtocolVersion],
    runtime_ir_versions: [options.plan.runtimeIRVersion],
    batch_size: options.batchSize ?? 64,
  });

  processHandle.stdin?.write(`${request}\n`);

  try {
    return await options.client.ingestAuthoring(
      options.sessionId,
      options.buildId,
      compilerFrames(
        processHandle,
        stderrPromise,
        options.plan.compilerExecutable,
      ),
    );
  } catch (error: unknown) {
    try {
      processHandle.kill();
    } catch {
      // Process may already have terminated after emitting a typed error frame.
    }
    throw error;
  } finally {
    try {
      processHandle.stdin?.end();
    } catch {
      // stdin may already be closed by the compiler.
    }
  }
}
