import { expect, test } from "bun:test";
import type { Command } from "commander";

import { CLI_RESULT_VERSION, machineResult } from "#root/src/cli/machine.js";
import { CLI_OPERATION_PARITY } from "#root/src/cli/parity.js";
import { createProgram } from "#root/src/cli/program.js";

function commandAt(root: Command, path: readonly string[]): Command {
  let current = root;
  for (const name of path) {
    const next = current.commands.find((command) => command.name() === name);
    if (next === undefined)
      throw new Error(`missing command ${path.join(" ")}`);
    current = next;
  }
  return current;
}

function hasOption(command: Command, long: string): boolean {
  return command.options.some((option) => option.long === long);
}

test("advanced CLI parity registry points to real automation-capable commands", () => {
  const program = createProgram();

  for (const entry of CLI_OPERATION_PARITY) {
    const command = commandAt(program, entry.command);
    if (entry.json) expect(hasOption(command, "--json")).toBe(true);
    if (entry.noInput) expect(hasOption(command, "--no-input")).toBe(true);
    for (const argument of entry.automationArgs ?? []) {
      if (argument.startsWith("--")) {
        expect(hasOption(command, argument)).toBe(true);
      }
    }
  }
});

test("generation and saved-plan commands expose conflict resolution choices", () => {
  const program = createProgram();
  for (const name of ["generate", "plan", "apply"] as const) {
    const command = commandAt(program, [name]);
    expect(hasOption(command, "--conflicts")).toBe(true);
  }
});

test("parity operation ids are unique and every TUI operation is scriptable", () => {
  const ids = CLI_OPERATION_PARITY.map((entry) => entry.operation);
  expect(new Set(ids).size).toBe(ids.length);

  const tui = CLI_OPERATION_PARITY.filter((entry) => entry.tui);
  expect(tui.map((entry) => entry.operation).sort()).toEqual([
    "doctor",
    "generate.preview",
    "pack.search",
    "plan",
    "server.info",
    "status",
    "validate",
  ]);
  expect(tui.every((entry) => entry.json && entry.noInput)).toBe(true);
});

test("machine results share one stable top-level envelope", () => {
  expect(machineResult("validate", "valid", { valid: true })).toEqual({
    version: CLI_RESULT_VERSION,
    operation: "validate",
    status: "valid",
    code: null,
    result: { valid: true },
  });
});
