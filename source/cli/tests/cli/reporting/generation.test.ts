import { afterEach, expect, spyOn, test } from "bun:test";
import { mkdtemp, readFile, rm } from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import {
  GenerationReporter,
  renderArgvPreview,
  renderOutputExcerpt,
} from "#root/src/cli/reporting/generation.js";
import {
  Diagnostic,
  GeneratedArtifact,
} from "#root/src/contracts/foundation.js";
import { ArtifactChange } from "#root/src/workspace/artifacts.js";

const logs: string[] = [];
const errors: string[] = [];
const _logSpy = spyOn(console, "log").mockImplementation(
  (message?: unknown) => {
    logs.push(String(message ?? ""));
  },
);
const _errorSpy = spyOn(console, "error").mockImplementation(
  (message?: unknown) => {
    errors.push(String(message ?? ""));
  },
);

afterEach(() => {
  logs.length = 0;
  errors.length = 0;
});

test("json reporter writes exactly one JSON document", () => {
  const reporter = new GenerationReporter({
    mode: "json",
    verbose: true,
    color: false,
    diffMode: "stat",
  });

  reporter.generationStarted("generate-1");
  reporter.note("hidden human note");
  reporter.verdict({ status: "ok", pending: 0 });

  expect(errors).toEqual([]);
  expect(logs).toHaveLength(1);
  expect(JSON.parse(logs[0] ?? "{}")).toEqual({
    version: "dryv.cli.result/v1alpha1",
    operation: "generate",
    status: "ok",
    code: null,
    result: {
      events: [{ type: "generation.started", requestId: "generate-1" }],
      result: { status: "ok", pending: 0 },
    },
  });
});

test("json reporter keeps diagnostics inside the single result document", () => {
  const reporter = new GenerationReporter({
    mode: "json",
    verbose: false,
    color: true,
    diffMode: "stat",
  });

  reporter.diagnostic(
    new Diagnostic("error", "generation.test", "test failure", "test"),
  );
  reporter.actionFailed("check", 2, "broken\n");
  reporter.verdict({ status: "failed", pending: 1 });

  expect(errors).toEqual([]);
  expect(logs).toHaveLength(1);
  const result = JSON.parse(logs[0] ?? "{}") as {
    result: { events: Array<{ type: string }> };
  };
  expect(result.result.events.map((event) => event.type)).toEqual([
    "diagnostic",
    "action.failed",
  ]);
});

test("quiet reporter suppresses normal progress but keeps final verdict", () => {
  const reporter = new GenerationReporter({
    mode: "quiet",
    verbose: false,
    color: false,
    diffMode: "stat",
  });

  reporter.generationStarted("generate-1");
  reporter.note("hidden human note");
  reporter.verdict({ status: "ok" });

  expect(logs).toHaveLength(1);
  expect(logs[0]).toMatch(/^✓ up to date · [\d.]+s$/);
});

test("plain reporter emits no ANSI escapes", () => {
  const reporter = new GenerationReporter({
    mode: "plain",
    verbose: true,
    color: false,
    diffMode: "stat",
  });

  reporter.success("Generated output is ready.");

  // biome-ignore lint/suspicious/noControlCharactersInRegex: Assert generated logs contain no ANSI colors.
  expect(logs.join("\n")).not.toMatch(/\u001B\[[0-9;]*m/);
  expect(logs[0]).toBe("✓ Generated output is ready.");
});

test("generation reporting module does not import the API client", async () => {
  const source = await readFile(
    new URL("../../../src/cli/reporting/generation.ts", import.meta.url),
    "utf8",
  );

  expect(source).not.toContain("DryvApiClient");
  expect(source).not.toContain("../api/client");
});

function artifact(
  id: number,
  path: string,
  content = `generated ${id}\n`,
): GeneratedArtifact {
  return new GeneratedArtifact(`artifact-${id}`, path, "write", content, []);
}

test("default change summary stays bounded for many changed files", () => {
  const reporter = new GenerationReporter({
    mode: "plain",
    verbose: false,
    color: false,
    diffMode: "stat",
  });
  const changes = Array.from(
    { length: 39_000 },
    (_, index) =>
      new ArtifactChange(
        "create",
        artifact(index, `src/generated-${index}.ts`),
      ),
  );

  reporter.changes(changes);

  expect(logs.length).toBeLessThan(12);
  expect(logs.join("\n")).toContain("39000 create");
  expect(logs.join("\n")).toContain("+38992 more");
});

test("names diff mode prints changed paths without full patch content", () => {
  const reporter = new GenerationReporter({
    mode: "plain",
    verbose: false,
    color: false,
    diffMode: "names",
  });

  reporter.changes([
    new ArtifactChange("create", artifact(1, "src/a.ts")),
    new ArtifactChange("modify", artifact(2, "src/b.ts", "new\n"), "old\n"),
  ]);

  expect(logs).toContain("+ src/a.ts");
  expect(logs).toContain("~ src/b.ts");
  expect(logs.join("\n")).not.toContain("@@");
});

test("full diff mode keeps complete unified patches on explicit request", () => {
  const reporter = new GenerationReporter({
    mode: "plain",
    verbose: false,
    color: false,
    diffMode: "full",
  });

  reporter.changes([
    new ArtifactChange("modify", artifact(1, "src/a.ts", "new\n"), "old\n"),
  ]);

  expect(logs.join("\n")).toContain("--- a/src/a.ts");
  expect(logs.join("\n")).toContain("+++ b/src/a.ts");
  expect(logs.join("\n")).toContain("-old");
  expect(logs.join("\n")).toContain("+new");
});

test("project-owned scaffold skips collapse by default and expand when verbose", () => {
  const reporter = new GenerationReporter({
    mode: "plain",
    verbose: false,
    color: false,
    diffMode: "stat",
  });

  reporter.changes([
    new ArtifactChange(
      "skip",
      artifact(1, "src/scaffold-a.ts", "a\n"),
      "custom a\n",
    ),
    new ArtifactChange(
      "skip",
      artifact(2, "src/scaffold-b.ts", "b\n"),
      "custom b\n",
    ),
  ]);

  expect(logs[0]).toBe("2 project-owned scaffold files untouched.");
  expect(logs.join("\n")).not.toContain("src/scaffold-a.ts");

  logs.length = 0;
  const verboseReporter = new GenerationReporter({
    mode: "plain",
    verbose: true,
    color: false,
    diffMode: "stat",
  });
  verboseReporter.changes([
    new ArtifactChange(
      "skip",
      artifact(1, "src/scaffold-a.ts", "a\n"),
      "custom a\n",
    ),
  ]);

  expect(logs[0]).toContain("SKIP src/scaffold-a.ts");
});

test("action argv preview is structural and bounded", () => {
  const argv = [
    "bun",
    "run",
    "test",
    ...Array.from({ length: 20 }, (_, index) => `file-${index}.ts`),
  ];

  expect(renderArgvPreview(argv)).toBe(
    "bun run test file-0.ts file-1.ts file-2.ts file-3.ts ... +16 args",
  );
  expect(renderArgvPreview(argv, true)).toContain("file-19.ts");
});

test("action output excerpts are bounded with exact omitted count", () => {
  const output = Array.from({ length: 12 }, (_, index) => `line ${index}`).join(
    "\n",
  );

  expect(renderOutputExcerpt(output, 3)).toEqual([
    "line 0",
    "line 1",
    "line 2",
    "... 9 more lines",
  ]);
  expect(renderOutputExcerpt("", 3)).toEqual([]);
});

test("action reporting previews commands and keeps full argv in json", () => {
  const reporter = new GenerationReporter({
    mode: "json",
    verbose: false,
    color: false,
    diffMode: "stat",
  });
  const argv = [
    "bun",
    "run",
    "test",
    ...Array.from({ length: 10 }, (_, index) => `file-${index}.ts`),
  ];

  reporter.actionStarted("test", "app", argv);
  reporter.verdict({ status: "ok" });

  const document = JSON.parse(logs[0] ?? "{}") as {
    result: { events: Array<{ argv?: string[] }> };
  };
  expect(document.result.events[0]?.argv).toEqual(argv);
});

function reporterFor(verbose = false): GenerationReporter {
  return new GenerationReporter({
    mode: "plain",
    verbose,
    color: false,
    diffMode: "stat",
  });
}

test("successful actions collapse to one line and failures keep their output", () => {
  const reporter = reporterFor();
  const output = Array.from({ length: 12 }, (_, index) => `line ${index}`).join(
    "\n",
  );
  const argv = ["ruff", "format", "a.py", "b.py"];

  reporter.actionStarted("format", "routes", argv);
  reporter.actionSucceeded("format", output);
  reporter.actionStarted("lint", "routes", argv);
  reporter.actionSucceeded("lint", output);
  reporter.changes([]);
  expect(logs).toEqual(["✓ formatted  format (routes), lint (routes)"]);

  reporter.actionStarted("test", "app", argv);
  reporter.actionFailed("test", 2, output);
  expect(errors.join("\n")).toContain("test exited with 2");
  expect(errors.join("\n")).toContain("ruff format … 2 more arguments");
  expect(errors.join("\n")).toContain("... 4 more lines");
});

test("warnings are counted once unless verbose", () => {
  const warning = new Diagnostic("warning", "planner.x", "static", "pack");
  const reporter = reporterFor();
  reporter.diagnostic(warning);
  reporter.diagnostic(warning);
  reporter.changes([]);
  expect(logs).toEqual(["! 2 warnings · -v to show"]);
  expect(errors).toEqual([]);

  reporterFor(true).diagnostic(warning);
  expect(errors.join("\n")).toContain("planner.x");
});

test("the verdict says applied only when files changed", () => {
  reporterFor().verdict({ status: "applied", pending: 3 });
  reporterFor().verdict({ status: "not-applied", pending: 1 });

  expect(logs[0]).toStartWith("✓ applied 3 changes");
  expect(logs[1]).toContain("1 change pending");
  expect(logs[1]).toContain("dryv generate --yes");
});

test("action reporting writes complete output to the run log", async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), "dryv-report-log-"));
  try {
    const logPath = path.join(root, "run.log");
    const reporter = new GenerationReporter({
      mode: "plain",
      verbose: false,
      color: false,
      diffMode: "stat",
    });
    const output = Array.from(
      { length: 20 },
      (_, index) => `line ${index}`,
    ).join("\n");

    reporter.setLogPath(logPath);
    reporter.actionFailed("typecheck", 2, output);

    const log = await readFile(logPath, "utf8");
    expect(log).toContain("[action typecheck] exit=2");
    expect(log).toContain("line 19");
    expect(errors.join("\n")).toContain(`full output -> ${logPath}`);
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});

test("full diff mode preserves unified source patches", () => {
  const reporter = new GenerationReporter({
    mode: "plain",
    verbose: false,
    color: false,
    diffMode: "full",
  });

  reporter.changes([
    new ArtifactChange(
      "modify",
      artifact(1, "src/user.ts", "export class User {}\n"),
      "class User {}\n",
    ),
  ]);

  expect(logs.join("\n")).toContain("--- a/src/user.ts");
  expect(logs.join("\n")).toContain("+++ b/src/user.ts");
  expect(logs.join("\n")).toContain("-class User {}");
  expect(logs.join("\n")).toContain("+export class User {}");
});
