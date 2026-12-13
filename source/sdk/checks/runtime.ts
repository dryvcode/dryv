#!/usr/bin/env bun
/** Lint, typecheck and test the JSON-RPC runtime in source/runtime/jsonrpc. */
import { join, resolve } from "node:path";

const RUNTIME = resolve(import.meta.dir, "../../runtime/jsonrpc");
const rust = join(RUNTIME, "rust");
const typescript = join(RUNTIME, "typescript");

const steps: [cwd: string, args: string[]][] = [
  [rust, ["cargo", "clippy", "--all-targets", "--", "-D", "warnings"]],
  [rust, ["cargo", "test"]],
  [typescript, ["bun", "install", "--frozen-lockfile"]],
  [typescript, ["bun", "run", "typecheck"]],
  [typescript, ["bun", "run", "test"]],
];

for (const [cwd, args] of steps) {
  const { exitCode } = Bun.spawnSync(args, {
    cwd,
    stdout: "inherit",
    stderr: "inherit",
  });
  if (exitCode !== 0) process.exit(exitCode);
}
