import { spawn, type ChildProcess, type SpawnOptions } from "node:child_process";

import { LineDecoder } from "./framing.ts";
import type { Transport } from "./transport.ts";

export interface StdioOptions {
  command: string;
  args?: string[];
  cwd?: string;
  env?: Record<string, string | undefined>;
  /** Receives the child's stderr (logs). Default: discarded. */
  onStderr?: (text: string) => void;
}

/** Runs the daemon as a child process and talks to it over its stdin and stdout. */
export class StdioTransport implements Transport {
  private readonly child: ChildProcess;
  private readonly decoder = new LineDecoder();
  private lineHandler: (line: string) => void = () => {};
  private closeHandler: (error?: Error) => void = () => {};
  private closed = false;
  private spawnError: Error | undefined;

  constructor(options: StdioOptions) {
    const spawnOptions: SpawnOptions = {
      stdio: ["pipe", "pipe", "pipe"],
      ...(options.cwd === undefined ? {} : { cwd: options.cwd }),
      env: { ...process.env, ...options.env },
    };
    this.child = spawn(options.command, options.args ?? [], spawnOptions);
    this.child.stdout?.on("data", (chunk: Buffer) => {
      try {
        for (const line of this.decoder.push(chunk)) this.lineHandler(line);
      } catch (error) {
        this.fail(error instanceof Error ? error : new Error(String(error)));
      }
    });
    this.child.stderr?.on("data", (chunk: Buffer) => options.onStderr?.(chunk.toString("utf8")));
    this.child.stdin?.on("error", () => {});
    this.child.on("error", (error) => {
      this.spawnError = error;
      this.finish(error);
    });
    this.child.on("close", (code, signal) => {
      this.finish(
        code === 0 || this.closedByUs ? undefined : new Error(`daemon exited (${signal ?? `code ${code}`})`),
      );
    });
  }

  private closedByUs = false;

  private fail(error: Error): void {
    this.closedByUs = true;
    this.child.kill();
    this.finish(error);
  }

  private finish(error?: Error): void {
    if (this.closed) return;
    this.closed = true;
    this.closeHandler(error ?? this.spawnError);
  }

  send(line: string): void {
    if (this.closed) throw new Error("transport is closed");
    this.child.stdin?.write(line);
  }

  onLine(handler: (line: string) => void): void {
    this.lineHandler = handler;
  }

  onClose(handler: (error?: Error) => void): void {
    this.closeHandler = handler;
  }

  close(): void {
    this.closedByUs = true;
    this.child.stdin?.end();
    // A well-behaved daemon exits when stdin closes; do not leave it behind otherwise.
    const timer = setTimeout(() => this.child.kill(), 2000);
    timer.unref();
    this.child.once("close", () => clearTimeout(timer));
  }
}
