import { TESTS_ROOT } from "#root/tests/support/paths.ts";
import { expect, test } from "bun:test";
import { join } from "node:path";

// A result of several megabytes printed to a pipe must arrive whole: the CLI used to exit right after
// printing and the reader got only the first 64 KiB.
test("a large --json result written to a pipe is not truncated", async () => {
  const root = join(TESTS_ROOT, "..");
  const script = `
    import { Command } from "commander";
    import { printMachineResult } from ${JSON.stringify(join(root, "src/cli/machine.ts"))};
    import { runProgram } from ${JSON.stringify(join(root, "src/cli/run.ts"))};
    const program = new Command().name("dryv");
    program.command("big").option("--json").action(() => {
      printMachineResult("big", "ok", { items: Array.from({ length: 60000 }, (_, i) => ({ i, text: "x".repeat(40) })) });
    });
    await runProgram(program, ["bun", "dryv", "big", "--json"]);
  `;
  const child = Bun.spawn(["bun", "-e", script], {
    stdout: "pipe",
    stderr: "pipe",
    cwd: root,
  });
  const text = await new Response(child.stdout).text();
  await child.exited;
  expect(text.length).toBeGreaterThan(3_000_000);
  expect(JSON.parse(text).result.items).toHaveLength(60000);
});
