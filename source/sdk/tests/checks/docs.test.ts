import { afterEach, describe, expect, test } from "bun:test";
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import {
  checkMarkdown,
  checkSnippets,
  type Manifest,
  maintainedMarkdown,
  parseManifest,
  reachableDocuments,
  validateManifest,
  validateRepository,
} from "#repo/source/sdk/checks/docs.ts";

const roots: string[] = [];
function fixture(): string {
  const root = mkdtempSync(join(tmpdir(), "dryv-docs-"));
  roots.push(root);
  return root;
}
function put(root: string, path: string, text: string): void {
  mkdirSync(dirname(join(root, path)), { recursive: true });
  writeFileSync(join(root, path), text);
}
function git(root: string, ...args: string[]): void {
  const result = Bun.spawnSync(["git", ...args], { cwd: root });
  if (result.exitCode) throw new Error(result.stderr.toString());
}
function manifest(): Manifest {
  return {
    documents: [
      {
        id: "intro",
        path: "docs/documentation/README.md",
        title: "Intro",
        audience: "public",
        state: "current",
        route: "/docs",
      },
    ],
    snippets: [],
    retired: [],
  };
}
afterEach(() => {
  for (const root of roots.splice(0))
    rmSync(root, { recursive: true, force: true });
});

describe("Markdown references", () => {
  test("checks links, reference definitions, image paths and duplicate heading anchors", () => {
    const root = fixture();
    put(
      root,
      "docs/documentation/target.md",
      "# Target\n\n## Same heading\n\n## Same heading\n",
    );
    put(root, "docs/documentation/icon.svg", "<svg/>");
    put(root, "docs/documentation/README.md", "# Intro\n");
    const valid =
      "[Target][ref]\n\n[ref]: target.md#same-heading-1\n\n![Icon](icon.svg)\n\n[Self](#intro)\n";
    expect(
      checkMarkdown(
        root,
        "docs/documentation/README.md",
        `# Intro\n\n${valid}`,
      ),
    ).toEqual([]);
    expect(
      checkMarkdown(
        root,
        "docs/documentation/README.md",
        "[Wrong](target.md#absent)\n![Missing](missing.png)\n",
      ).map((item) => item.message),
    ).toEqual(["missing anchor: target.md#absent", "broken link: missing.png"]);
  });
  test("ignores examples in fences and external URLs, but reports retired Platform paths", () => {
    const root = fixture();
    const text =
      "[Web](https://example.com)\n\n```md\n[Example](missing.md)\n`source/missing`\n```\n\n`source/apps/cli`\n";
    expect(
      checkMarkdown(root, "docs/documentation/README.md", text).map(
        (item) => item.message,
      ),
    ).toEqual(["referenced path does not exist: source/apps/cli"]);
  });
  test("requires a title and labeled code for current public pages, with historical warnings", () => {
    const root = fixture();
    const items = checkMarkdown(
      root,
      "docs/documentation/README.md",
      "```\noutput\n```\n<script>alert(1)</script>",
      { publicCurrent: true },
    );
    expect(items.some((item) => item.message.includes("language"))).toBe(true);
    expect(items.some((item) => item.message.includes("scripts"))).toBe(true);
    expect(items.some((item) => item.message.includes("page title"))).toBe(
      true,
    );
    expect(
      checkMarkdown(root, "docs/old.md", "[Old](absent.md)", {
        historical: true,
      })[0].severity,
    ).toBe("warning");
  });
  test("does not expose ignored research through public links or snippet sources", () => {
    const root = fixture();
    put(root, ".docs/private.md", "# Private\n");
    const links = checkMarkdown(
      root,
      "docs/documentation/README.md",
      "# Intro\n\n[Private](../../.docs/private.md)\n\n[Unsafe](javascript:alert%281%29)\n",
      { publicCurrent: true },
    );
    expect(
      links.some((item) => item.message.includes("internal or generated")),
    ).toBe(true);
    expect(
      links.some((item) => item.message.includes("unsafe documentation URL")),
    ).toBe(true);
    const current = manifest();
    current.snippets = [
      {
        id: "private",
        document: "intro",
        source: ".docs/private.md",
        selection: "whole-file",
      },
    ];
    expect(
      validateManifest(current).some((item) =>
        item.message.includes("invalid snippet source"),
      ),
    ).toBe(true);
  });
  test("reports an anchor on a directory without an index instead of trying to read it", () => {
    const root = fixture();
    mkdirSync(join(root, "docs/documentation/directory.md"), {
      recursive: true,
    });
    expect(
      checkMarkdown(
        root,
        "docs/documentation/README.md",
        "[Directory](directory.md#section)",
      )[0].message,
    ).toContain("no Markdown index");
  });
});

describe("Publication manifest", () => {
  test("rejects malformed YAML and invalid typed metadata", () => {
    expect(() => parseManifest("documents: []\ndocuments: []\n")).toThrow();
    expect(() =>
      parseManifest(
        "documents:\n  - {id: x, path: docs/x.md, title: X, audience: public, state: current, tracks: nope}\n",
      ),
    ).toThrow();
    expect(parseManifest("documents: []\n")).toEqual({
      documents: [],
      snippets: [],
      retired: [],
    });
  });
  test("rejects duplicate IDs, paths, routes and exposing design work", () => {
    const current = manifest();
    current.documents.push({ ...current.documents[0], audience: "design" });
    const messages = validateManifest(current).map((item) => item.message);
    expect(messages).toContain("duplicate document ID: intro");
    expect(messages).toContain(
      "duplicate document path: docs/documentation/README.md",
    );
    expect(messages).toContain("duplicate public route: /docs");
    expect(
      messages.some((value) => value.includes("only current public")),
    ).toBe(true);
  });
  test("keeps stable IDs through a move and requires explicit retirement for removals", () => {
    const previous = manifest();
    const current = manifest();
    current.documents[0].path = "docs/documentation/tutorials/intro.md";
    expect(validateManifest(current, previous)).toEqual([]);
    current.documents = [];
    expect(validateManifest(current, previous)[0].message).toContain(
      "explicit retirement",
    );
    current.retired = [
      { id: "intro", reason: "Merged into the maintained tutorial" },
    ];
    expect(validateManifest(current, previous)).toEqual([]);
  });
  test("rejects public labels on contributor, design and proposed pages", () => {
    for (const path of [
      "docs/contributing/guide.md",
      "docs/design/vision.md",
      "docs/README.md",
    ]) {
      const current = manifest();
      current.documents[0].path = path;
      expect(
        validateManifest(current).some((item) =>
          item.message.includes("public documentation must"),
        ),
      ).toBe(true);
    }
    const current = manifest();
    current.documents[0].state = "proposed";
    current.documents[0].route = undefined;
    expect(
      validateManifest(current).some((item) =>
        item.message.includes("public documentation must"),
      ),
    ).toBe(true);
  });
});

test("whole-file snippets detect source drift and wrong ownership", () => {
  const root = fixture();
  const current = manifest();
  current.snippets = [
    {
      id: "sample",
      document: "intro",
      source: "examples/sample.ts",
      selection: "whole-file",
      language: "ts",
    },
  ];
  put(root, "examples/sample.ts", "console.log(1);\n");
  put(
    root,
    "docs/documentation/README.md",
    "# Intro\n\n<!-- docs:snippet sample -->\n\n```ts\nconsole.log(1);\n```\n",
  );
  expect(checkSnippets(root, current)).toEqual([]);
  put(root, "examples/sample.ts", "console.log(2);\n");
  expect(checkSnippets(root, current)[0].message).toContain(
    "stale snippet sample",
  );
  current.snippets[0].document = "other";
  expect(checkSnippets(root, current)[0].message).toContain("wrongly owned");
});

test("documentation reachability follows reference links and directory indexes, not code samples", () => {
  const root = fixture();
  const current = manifest();
  current.documents[0].path = "docs/README.md";
  current.documents[0].audience = "contributor";
  current.documents[0].route = undefined;
  current.documents.push({
    id: "guide",
    path: "docs/guides/README.md",
    title: "Guide",
    audience: "public",
    state: "current",
  });
  current.documents.push({
    id: "orphan",
    path: "docs/orphan.md",
    title: "Orphan",
    audience: "public",
    state: "current",
  });
  put(
    root,
    "docs/README.md",
    "# Intro\n\n[Guide][guide]\n\n[guide]: guides/\n\n```md\n[Orphan](orphan.md)\n```\n",
  );
  put(root, "docs/guides/README.md", "# Guide\n");
  put(root, "docs/orphan.md", "# Orphan\n");
  expect([...reachableDocuments(root, current)].sort()).toEqual([
    "docs/README.md",
    "docs/guides/README.md",
  ]);
});

test("repository checks include unstaged Markdown, exclude ignored research and validate check names", () => {
  const root = fixture();
  git(root, "init", "-q");
  put(root, ".gitignore", ".docs/\n");
  put(root, ".docs/private.md", "# Private\n");
  put(root, "docs/documentation/README.md", "# Intro\n");
  put(root, "docs/new.md", "# Unindexed\n");
  put(
    root,
    "package.json",
    JSON.stringify({ scripts: { "check:docs": "bun docs.ts" } }),
  );
  const current = manifest();
  current.documents[0].checks = ["missing"];
  put(root, "docs/manifest.yaml", JSON.stringify(current));
  expect(maintainedMarkdown(root)).toEqual([
    "docs/documentation/README.md",
    "docs/new.md",
  ]);
  const messages = validateRepository({ root }).problems.map(
    (item) => item.message,
  );
  expect(messages).toContain("unindexed document: docs/new.md");
  expect(
    messages.some((message) =>
      message.includes("unknown package check missing"),
    ),
  ).toBe(true);
});

test("retired standalone notes cannot be reintroduced outside docs", () => {
  const root = fixture();
  git(root, "init", "-q");
  put(root, "package.json", "{}\n");
  const current = manifest();
  current.documents = [];
  put(root, "docs/manifest.yaml", JSON.stringify(current));
  const retired = [
    "assets/branding/TRADEMARKS.md",
    "source/engine/python/api/OBSERVABILITY.md",
    "source/plugins/authoring/python/compiler/ARCHITECTURE.md",
    "source/plugins/authoring/typescript/compiler/ARCHITECTURE.md",
    "source/plugins/authoring/python/compiler/tests/consumers/STATUS.md",
  ];
  for (const path of retired) put(root, path, "# Retired standalone note\n");
  const result = validateRepository({ root });
  expect(
    result.problems
      .filter((item) => item.message.includes("Markdown belongs"))
      .map((item) => item.file)
      .sort(),
  ).toEqual(retired.sort());
});

test("allows a changelog beside a pack manifest, and nowhere else", () => {
  const root = fixture();
  git(root, "init", "-q");
  put(root, "package.json", "{}\n");
  const current = manifest();
  current.documents = [];
  put(root, "docs/manifest.yaml", JSON.stringify(current));
  put(root, "packs/unit/demo/dryv.pack.yaml", "key: demo\n");
  put(root, "packs/unit/demo/CHANGELOG.md", "# Changelog\n");
  put(root, "source/tool/CHANGELOG.md", "# Changelog\n");
  expect(
    validateRepository({ root }).problems.map((item) => item.file),
  ).toEqual(["source/tool/CHANGELOG.md"]);
});

test("base comparison reports affected tracked sources and catches unapproved removal", () => {
  const root = fixture();
  git(root, "init", "-q");
  git(root, "config", "user.name", "Docs Test");
  git(root, "config", "user.email", "docs@example.invalid");
  put(root, "docs/documentation/README.md", "# Intro\n");
  put(root, "source/module.ts", "export const value = 1;\n");
  put(root, "package.json", "{}\n");
  const current = manifest();
  current.documents[0].tracks = ["source/**"];
  put(root, "docs/manifest.yaml", JSON.stringify(current));
  git(root, "add", ".");
  git(root, "commit", "-qm", "Initial documentation");
  put(root, "source/module.ts", "export const value = 2;\n");
  expect(validateRepository({ root }).impacted).toEqual([]);
  expect(validateRepository({ root, base: "HEAD" }).impacted).toEqual([
    "intro",
  ]);
  current.documents = [];
  put(root, "docs/manifest.yaml", JSON.stringify(current));
  expect(
    validateRepository({ root, base: "HEAD" }).problems.some((item) =>
      item.message.includes("explicit retirement"),
    ),
  ).toBe(true);
  expect(
    validateRepository({ root }).problems.some((item) =>
      item.message.includes("explicit retirement"),
    ),
  ).toBe(true);
  current.retired = [{ id: "intro", reason: "Merged into a maintained guide" }];
  put(root, "docs/manifest.yaml", JSON.stringify(current));
  expect(
    validateRepository({ root }).problems.some((item) =>
      item.message.includes("explicit retirement"),
    ),
  ).toBe(false);
});

test("a Git base predating the manifest permits initial manifest creation", () => {
  const root = fixture();
  git(root, "init", "-q");
  git(root, "config", "user.name", "Docs Test");
  git(root, "config", "user.email", "docs@example.invalid");
  put(root, "package.json", "{}\n");
  git(root, "add", ".");
  git(root, "commit", "-qm", "Before documentation manifest");
  put(
    root,
    "docs/manifest.yaml",
    JSON.stringify({ documents: [], snippets: [], retired: [] }),
  );
  expect(validateRepository({ root, base: "HEAD" }).problems).toEqual([]);
  expect(() => validateRepository({ root, base: "not-a-revision" })).toThrow();
});
