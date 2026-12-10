import { afterEach, describe, expect, test } from "bun:test";
import { mkdtemp, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import path from "node:path";
import prettier from "prettier";
import YAML from "yaml";
import { planActionAdd } from "#root/src/workspace/action-presets.js";
import { planConfigure } from "#root/src/workspace/configure.js";

const roots: string[] = [];
afterEach(async () => {
  await Promise.all(
    roots.splice(0).map((r) => rm(r, { recursive: true, force: true })),
  );
});

async function project(document: unknown): Promise<string> {
  const root = await mkdtemp(path.join(tmpdir(), "dryv-preset-"));
  roots.push(root);
  await writeFile(
    path.join(root, "dryv.yaml"),
    YAML.stringify(document),
    "utf8",
  );
  return root;
}

const base = {
  version: "dryv/v1alpha1",
  destinations: {
    ir: { main: { path: ".dryv/ir" } },
    entities: { path: "src/entities", actions: [{ $ref: "#/actions/format" }] },
    server: { path: "src/server" },
  },
  actions: {
    format: {
      stage: "files",
      extensions: [".ts"],
      commands: [{ run: ["prettier", "--write", "$(files)"] }],
    },
  },
};

describe("action presets", () => {
  test("adds the action and puts it before formatters on every code destination", async () => {
    const root = await project(base);
    const change = await planActionAdd({
      root,
      preset: "clean-imports-typescript",
      destinations: [],
    });
    const out = YAML.parse(change.content);
    expect(out.actions["clean-imports-typescript"].stage).toBe("files");
    expect(out.actions["clean-imports-typescript"].commands).toEqual([
      "clean-imports-typescript",
    ]);
    expect(
      out.commands.find(
        (command: { id: string }) => command.id === "clean-imports-typescript",
      ).run,
    ).toContain("--only=correctness/noUnusedImports");
    expect(out.destinations.entities.actions).toEqual([
      { $ref: "#/actions/clean-imports-typescript" },
      { $ref: "#/actions/format" },
    ]);
    expect(out.destinations.server.actions).toEqual([
      { $ref: "#/actions/clean-imports-typescript" },
    ]);
    expect(out.destinations.ir.main.actions).toBeUndefined(); // the IR destination is not code
  });

  test("is idempotent and can target one destination", async () => {
    const root = await project(base);
    const first = await planActionAdd({
      root,
      preset: "clean-imports-python",
      destinations: ["server"],
    });
    await writeFile(path.join(root, "dryv.yaml"), first.content, "utf8");
    const second = await planActionAdd({
      root,
      preset: "clean-imports-python",
      destinations: ["server"],
    });
    const out = YAML.parse(second.content);
    expect(out.destinations.server.actions).toHaveLength(1);
    expect(out.commands).toHaveLength(1);
    expect(second.content).toBe(first.content);
    expect(out.destinations.entities.actions).toEqual([
      { $ref: "#/actions/format" },
    ]);
  });

  test("rejects conflicting registry IDs without overwriting commands", async () => {
    const root = await project({
      ...base,
      commands: [{ id: "clean-imports-go", run: ["different-tool"] }],
    });
    await expect(
      planActionAdd({ root, preset: "clean-imports-go", destinations: [] }),
    ).rejects.toThrow("different definition");
  });

  test("keeps registered argv on one line through Prettier and configure", async () => {
    const root = await project(base);
    const first = await planActionAdd({
      root,
      preset: "clean-imports-typescript",
      destinations: [],
    });
    const formatted = await prettier.format(first.content, { parser: "yaml" });
    expect(formatted).toContain(
      'run: [npx, --yes, "@biomejs/biome@2", lint, --write, --unsafe, --only=correctness/noUnusedImports, $(files)]',
    );
    await writeFile(path.join(root, "dryv.yaml"), formatted, "utf8");
    const configured = await planConfigure({ root, cache: "disabled" });
    expect(
      await prettier.format(configured.content, { parser: "yaml" }),
    ).toContain(
      'run: [npx, --yes, "@biomejs/biome@2", lint, --write, --unsafe, --only=correctness/noUnusedImports, $(files)]',
    );
  });

  test("rejects unknown presets and destinations", async () => {
    const root = await project(base);
    await expect(
      planActionAdd({ root, preset: "nope", destinations: [] }),
    ).rejects.toThrow("unknown action preset");
    await expect(
      planActionAdd({ root, preset: "clean-imports-go", destinations: ["ir"] }),
    ).rejects.toThrow("unknown destination");
  });
});
