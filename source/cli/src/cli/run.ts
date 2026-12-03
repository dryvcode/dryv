import { type Command, CommanderError } from "commander";

import { CLI_DIAGNOSTIC, printMachineResult } from "./machine.ts";
import { printFatalError } from "./output.ts";

/**
 * Parse `argv` with a built program and turn failures into the CLI's exit codes and, with `--json`, its
 * machine-readable error documents. The `dryv` executable and host applications that embed the CLI
 * share this one path.
 */
export async function runProgram(
  program: Command,
  argv: readonly string[] = process.argv,
): Promise<void> {
  const json = argv.includes("--json");
  program.exitOverride();
  program.configureOutput({
    writeErr: (message) => {
      if (!json) process.stderr.write(message);
    },
  });

  try {
    await program.parseAsync([...argv]);
  } catch (error: unknown) {
    if (error instanceof CommanderError) {
      if (
        error.code === "commander.helpDisplayed" ||
        error.code === "commander.version"
      ) {
        process.exitCode = 0;
      } else if (json) {
        const missing =
          error.code === "commander.missingArgument" ||
          error.code === "commander.optionMissingArgument";
        printMachineResult(
          "cli",
          missing ? "input-required" : "argument-error",
          {
            commanderCode: error.code,
            message: error.message,
          },
          missing ? CLI_DIAGNOSTIC.inputRequired : CLI_DIAGNOSTIC.argumentError,
        );
        process.exitCode = error.exitCode;
      } else {
        printFatalError(error);
        process.exitCode = error.exitCode;
      }
    } else if (json) {
      const message = error instanceof Error ? error.message : String(error);
      printMachineResult(
        "cli",
        "failed",
        { message },
        CLI_DIAGNOSTIC.operationFailed,
      );
      process.exitCode = 1;
    } else {
      printFatalError(error);
      process.exitCode = 1;
    }
  }
  await flushStdio();
}

/**
 * Wait until everything written to stdout and stderr has been handed to the operating system. A result
 * of several megabytes printed to a pipe is otherwise cut off at the pipe buffer (64 KiB) when the
 * process ends right after printing.
 */
export async function flushStdio(): Promise<void> {
  for (const stream of [process.stdout, process.stderr]) {
    await new Promise<void>((resolve) => {
      if (!stream.write("", () => resolve()))
        stream.once("drain", () => resolve());
    });
  }
}
