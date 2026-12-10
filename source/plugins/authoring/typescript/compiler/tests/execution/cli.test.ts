import { TESTS_ROOT } from "#root/tests/support/paths.ts";
import { describe, expect, test } from "bun:test";
import path from "node:path";

import { COMPILER_VERSION } from "#root/src/version.js";

async function text(
  stream: ReadableStream<Uint8Array> | null,
): Promise<string> {
  return stream === null ? "" : await new Response(stream).text();
}

describe("compiler executable", () => {
  test("--version is machine-readable", async () => {
    const child = Bun.spawn(
      [
        process.execPath,
        path.join(TESTS_ROOT, "..", "bin", "dryv-ts.ts"),
        "--version",
      ],
      { stdout: "pipe", stderr: "pipe" },
    );
    expect(await child.exited).toBe(0);
    expect((await text(child.stdout)).trim()).toBe(COMPILER_VERSION);
    expect(await text(child.stderr)).toBe("");
  });

  test("stdio emits JSONL protocol only", async () => {
    const entrypoint = path.join(TESTS_ROOT, "fixtures", "valid.ts");
    const child = Bun.spawn(
      [
        process.execPath,
        path.join(TESTS_ROOT, "..", "bin", "dryv-ts.ts"),
        "stdio",
      ],
      { stdin: "pipe", stdout: "pipe", stderr: "pipe" },
    );
    child.stdin.write(
      `${JSON.stringify({
        type: "compile-request",
        session_id: "test",
        entrypoint,
        protocol_versions: ["dryv.authoring/v1alpha1"],
        runtime_ir_versions: ["dryv.ir/v1alpha1"],
        batch_size: 2,
      })}\n`,
    );
    child.stdin.end();
    expect(await child.exited).toBe(0);
    const stdout = await text(child.stdout);
    expect(await text(child.stderr)).toBe("");
    const frames = stdout
      .trim()
      .split("\n")
      .map((line) => JSON.parse(line) as { type: string });
    expect(frames[0]?.type).toBe("provider-hello");
    expect(frames.at(-1)?.type).toBe("end");
  });
});
