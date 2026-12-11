/**
 * Process helpers shared by the checkout-based CLI on Node, Bun and Deno.
 */
import { type StdioOptions, spawn } from "node:child_process";
import {
  accessSync,
  closeSync,
  constants,
  openSync,
  readSync,
  realpathSync,
  statSync,
} from "node:fs";
import { delimiter, isAbsolute, join, resolve } from "node:path";
import { Readable, type Writable } from "node:stream";

type Stdio = "pipe" | "ignore" | "inherit";

export type SpawnOptions<Out extends Stdio = Stdio> = {
  cwd?: string;
  env?: NodeJS.ProcessEnv;
  stdin?: Stdio;
  stdout?: Out;
  stderr?: Out;
};

export type ProcessHandle = {
  /** The child's stdout; `null` unless stdout is "pipe". */
  stdout: ReadableStream<Uint8Array> | null;
  /** The child's stderr; `null` unless stderr is "pipe". */
  stderr: ReadableStream<Uint8Array> | null;
  /** The child's stdin; `null` unless stdin is "pipe". */
  stdin: Writable | null;
  /** Resolves with the exit code; rejects when the process can't start (for example ENOENT). */
  exited: Promise<number>;
  kill(): void;
};

export function spawnProcess(
  command: readonly string[],
  options: SpawnOptions & { readonly stdinInput?: string } = {},
): ProcessHandle {
  const [executable, ...args] = command;
  if (executable === undefined) throw new Error("spawnProcess needs a command");
  const stdio: StdioOptions = [
    options.stdinInput !== undefined ? "pipe" : (options.stdin ?? "ignore"),
    options.stdout ?? "pipe",
    options.stderr ?? "pipe",
  ];
  const child = spawn(executable, args, {
    ...(options.cwd === undefined ? {} : { cwd: options.cwd }),
    env: options.env ?? process.env,
    stdio,
    windowsHide: true,
  });
  const exited = new Promise<number>((resolveExit, rejectExit) => {
    child.once("error", rejectExit);
    child.once("close", (code, signal) =>
      resolveExit(code ?? (signal === null ? 0 : 1)),
    );
  });
  if (options.stdinInput !== undefined) child.stdin?.end(options.stdinInput);
  const web = (stream: Readable | null): ReadableStream<Uint8Array> | null =>
    stream === null
      ? null
      : (Readable.toWeb(stream) as unknown as ReadableStream<Uint8Array>);
  return {
    stdout: web(child.stdout),
    stderr: web(child.stderr),
    stdin: child.stdin,
    exited,
    kill: () => {
      child.kill();
    },
  };
}

export async function streamText(
  stream: ReadableStream<Uint8Array> | null,
): Promise<string> {
  if (stream === null) return "";
  return await new Response(stream).text();
}

export function sleep(milliseconds: number): Promise<void> {
  return new Promise((resolveSleep) => setTimeout(resolveSleep, milliseconds));
}

function executableFile(path: string): boolean {
  try {
    if (!statSync(path).isFile()) return false;
    if (process.platform !== "win32") accessSync(path, constants.X_OK);
    return true;
  } catch {
    return false;
  }
}

/** Finds an executable like `which`: a path is resolved against `cwd`, a bare name is searched on PATH. */
export function which(
  command: string,
  options: { cwd?: string; PATH?: string } = {},
): string | null {
  const extensions =
    process.platform === "win32"
      ? [
          "",
          ...(process.env.PATHEXT ?? ".EXE;.CMD;.BAT;.COM")
            .split(";")
            .map((ext) => ext.toLowerCase()),
        ]
      : [""];
  const candidates = (base: string) => extensions.map((ext) => base + ext);
  if (isAbsolute(command) || command.includes("/") || command.includes("\\")) {
    const base = resolve(options.cwd ?? process.cwd(), command);
    return candidates(base).find(executableFile) ?? null;
  }
  const path = options.PATH ?? process.env.PATH ?? "";
  for (const directory of path.split(delimiter)) {
    if (directory === "") continue;
    const found = candidates(join(directory, command)).find(executableFile);
    if (found !== undefined) return found;
  }
  return null;
}

/** Run JS compiler shims using the client's runtime, rather than requiring a node shebang on PATH. */
export function executableCommand(
  executable: string,
  args: readonly string[],
): [string, ...string[]] {
  try {
    const resolved = realpathSync(executable);
    const descriptor = openSync(resolved, "r");
    const buffer = Buffer.alloc(256);
    let length: number;
    try {
      length = readSync(descriptor, buffer, 0, buffer.length, 0);
    } finally {
      closeSync(descriptor);
    }
    const header =
      buffer.subarray(0, length).toString("utf8").split("\n", 1)[0] ?? "";
    if (/^#!.*\b(node|bun)(?:\s|$)/.test(header)) {
      return [
        process.execPath,
        ...(process.versions.deno ? ["run", "-A"] : []),
        resolved,
        ...args,
      ];
    }
  } catch {
    // Let ordinary spawn report missing or inaccessible executables.
  }
  return [executable, ...args];
}
