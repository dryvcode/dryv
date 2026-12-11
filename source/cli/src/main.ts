import { createProgram } from "./cli/program.ts";
import { runProgram } from "./cli/run.ts";
import { stopThrowawayEngine } from "./engine/throwaway.ts";
import { registerIrCommands } from "./ir/command.ts";

const program = createProgram();
registerIrCommands(program);
try {
  await runProgram(program);
} finally {
  await stopThrowawayEngine();
}
