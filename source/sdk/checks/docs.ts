/** Validate maintained Markdown, its publication manifest and source-backed snippets. */
import { existsSync, readFileSync, statSync } from "node:fs";
import { dirname, extname, isAbsolute, relative, resolve } from "node:path";
import GithubSlugger from "github-slugger";
import type { Nodes, Root } from "mdast";
import remarkGfm from "remark-gfm";
import remarkParse from "remark-parse";
import { unified } from "unified";
import { parseDocument } from "yaml";

export interface DocumentEntry {
  id: string;
  path: string;
  title: string;
  audience: "public" | "contributor" | "design";
  state: "current" | "accepted" | "proposed" | "historical" | "superseded";
  route?: string;
  tracks?: string[];
  checks?: string[];
  evidence?: string[];
}
export interface SnippetEntry {
  id: string;
  document: string;
  source: string;
  selection: "whole-file";
  language?: string;
}
export interface RetiredEntry {
  id: string;
  reason: string;
  replacement?: string;
}
export interface Manifest {
  documents: DocumentEntry[];
  snippets: SnippetEntry[];
  retired: RetiredEntry[];
}
export interface Problem {
  file: string;
  message: string;
  line?: number;
  severity: "error" | "warning";
}
export interface CheckOptions {
  publicCurrent?: boolean;
  historical?: boolean;
}
export interface RepositoryOptions {
  root: string;
  manifestPath?: string;
  base?: string;
}
export interface CheckResult {
  problems: Problem[];
  files: string[];
  impacted: string[];
}

const parser = unified().use(remarkParse).use(remarkGfm);
type Node = Nodes;
function children(node: Node): Node[] {
  return "children" in node ? node.children : [];
}
function walk(node: Node, visit: (node: Node) => void): void {
  visit(node);
  for (const child of children(node)) walk(child, visit);
}
function textOf(node: Node): string {
  if ("value" in node) return node.value;
  if (node.type === "image") return node.alt ?? "";
  return children(node).map(textOf).join("");
}
function treeOf(text: string): Root {
  return parser.parse(text);
}
function headings(tree: Root): Set<string> {
  const slugger = new GithubSlugger();
  const result = new Set<string>();
  walk(tree, (node) => {
    if (node.type === "heading") result.add(slugger.slug(textOf(node)));
    if (node.type === "html") {
      for (const match of node.value.matchAll(
        /\b(?:id|name)=["']([^"']+)["']/g,
      ))
        result.add(match[1]);
    }
  });
  return result;
}
function contained(root: string, path: string): boolean {
  const rel = relative(root, path);
  return rel !== ".." && !rel.startsWith("../") && !isAbsolute(rel);
}
const internalPath =
  /(?:^|\/)(?:\.docs|node_modules|\.venv|_generated|\.packs|data)(?:\/|$)/;
function external(url: string): boolean {
  return /^(?:[a-z][a-z0-9+.-]*:|\/\/)/i.test(url);
}
function problem(file: string, message: string, node?: Node): Problem {
  return { file, message, severity: "error", line: node?.position?.start.line };
}

/** AST traversal deliberately excludes links and paths appearing inside code examples. */
export function checkMarkdown(
  root: string,
  file: string,
  text: string,
  options: CheckOptions = {},
): Problem[] {
  const problems: Problem[] = [];
  const tree = treeOf(text);
  const definitions = new Map<string, string>();
  walk(tree, (node) => {
    if (node.type === "definition")
      definitions.set(node.identifier.toLowerCase(), node.url);
  });
  const checkLink = (url: string, node: Node) => {
    if (/^(?:javascript|vbscript|data):/i.test(url)) {
      problems.push(problem(file, `unsafe documentation URL: ${url}`, node));
      return;
    }
    if (external(url)) return;
    let target: string;
    let fragment: string;
    try {
      const hash = url.indexOf("#");
      target = decodeURIComponent(hash < 0 ? url : url.slice(0, hash));
      fragment = decodeURIComponent(hash < 0 ? "" : url.slice(hash + 1));
    } catch {
      problems.push(problem(file, `invalid URL encoding: ${url}`, node));
      return;
    }
    const absolute = target.startsWith("/")
      ? resolve(root, `.${target}`)
      : resolve(dirname(resolve(root, file)), target || "");
    if (!contained(root, absolute)) {
      problems.push(problem(file, `link escapes repository: ${url}`, node));
      return;
    }
    let destination = target ? absolute : resolve(root, file);
    if (
      options.publicCurrent &&
      internalPath.test(relative(root, destination))
    ) {
      problems.push(
        problem(
          file,
          `public link targets internal or generated content: ${url}`,
          node,
        ),
      );
      return;
    }
    if (existsSync(destination) && statSync(destination).isDirectory()) {
      const index = resolve(destination, "README.md");
      if (existsSync(index)) destination = index;
    }
    if (!existsSync(destination)) {
      problems.push(problem(file, `broken link: ${url}`, node));
      return;
    }
    if (fragment && statSync(destination).isDirectory()) {
      problems.push(
        problem(file, `anchor target has no Markdown index: ${url}`, node),
      );
      return;
    }
    if (fragment && extname(destination).toLowerCase() === ".md") {
      const anchors = headings(treeOf(readFileSync(destination, "utf8")));
      if (!anchors.has(fragment))
        problems.push(problem(file, `missing anchor: ${url}`, node));
    }
  };
  let h1 = 0;
  walk(tree, (node) => {
    if (node.type === "heading" && node.depth === 1) h1++;
    if (node.type === "link" || node.type === "image")
      checkLink(node.url, node);
    if (node.type === "linkReference" || node.type === "imageReference") {
      const url = definitions.get(node.identifier.toLowerCase());
      if (url) checkLink(url, node);
      else
        problems.push(
          problem(file, `undefined reference: ${node.identifier}`, node),
        );
    }
    if (node.type === "inlineCode") {
      // Exact repository paths only: templates, globs and explanatory placeholders are not files.
      if (
        /^(?:source|scripts|examples|docs|assets|deploy)\/[A-Za-z0-9_./-]+\/?$/.test(
          node.value,
        )
      ) {
        if (!existsSync(resolve(root, node.value)))
          problems.push(
            problem(
              file,
              `referenced path does not exist: ${node.value}`,
              node,
            ),
          );
      }
    }
    if (!options.publicCurrent) return;
    if (node.type === "code" && !node.lang)
      problems.push(
        problem(
          file,
          "code fence requires a language (use text for output)",
          node,
        ),
      );
    if (node.type === "html") {
      const raw = node.value.trim();
      if (
        !/^<!--[\s\S]*-->$/.test(raw) &&
        !/^<\/?(?:details|summary|a|br|kbd|sup|sub)\b/i.test(raw)
      )
        problems.push(
          problem(
            file,
            "unsupported raw HTML or JSX; use portable Markdown",
            node,
          ),
        );
      if (/<script\b|\bon\w+\s*=|javascript:/i.test(raw))
        problems.push(
          problem(
            file,
            "scripts and event handlers are forbidden in documentation",
            node,
          ),
        );
    }
    if (
      node.type === "paragraph" &&
      /^(?:import\s.+\sfrom\s+["']|export\s+(?:default|const|function)\b)/m.test(
        textOf(node),
      )
    )
      problems.push(
        problem(file, "MDX imports/exports require a code fence", node),
      );
  });
  if (options.publicCurrent && h1 !== 1)
    problems.push(problem(file, `expected one page title (H1), found ${h1}`));
  if (options.historical) {
    for (const item of problems) item.severity = "warning";
  }
  return problems;
}

function record(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === "object" && !Array.isArray(value);
}
function strings(value: unknown): value is string[] {
  return (
    Array.isArray(value) &&
    value.every((item) => typeof item === "string" && item.trim())
  );
}
function validPath(value: string): boolean {
  return (
    !isAbsolute(value) &&
    !value.includes("\\") &&
    !value
      .split("/")
      .some((part) => part === ".." || part === "." || part === "")
  );
}

/** All unknown data stays at this parsing boundary; consumers receive named contracts. */
export function parseManifest(text: string): Manifest {
  const yaml = parseDocument(text, { uniqueKeys: true });
  if (yaml.errors.length)
    throw new Error(yaml.errors.map((error) => error.message).join("; "));
  const value: unknown = yaml.toJS();
  if (!record(value) || !Array.isArray(value.documents))
    throw new Error("manifest requires documents[]");
  const documents = value.documents.map((entry: unknown): DocumentEntry => {
    if (
      !record(entry) ||
      !["id", "path", "title"].every(
        (key) => typeof entry[key] === "string" && entry[key].trim(),
      ) ||
      !["public", "contributor", "design"].includes(String(entry.audience)) ||
      !["current", "accepted", "proposed", "historical", "superseded"].includes(
        String(entry.state),
      ) ||
      (entry.route !== undefined && typeof entry.route !== "string") ||
      ["tracks", "checks", "evidence"].some(
        (key) => entry[key] !== undefined && !strings(entry[key]),
      )
    )
      throw new Error(
        "invalid document entry: id, path, title, audience, state and typed optional metadata required",
      );
    return entry as unknown as DocumentEntry;
  });
  if (value.snippets !== undefined && !Array.isArray(value.snippets))
    throw new Error("snippets must be an array");
  const snippets = ((value.snippets ?? []) as unknown[]).map(
    (entry): SnippetEntry => {
      if (
        !record(entry) ||
        !["id", "document", "source"].every(
          (key) => typeof entry[key] === "string" && entry[key].trim(),
        ) ||
        entry.selection !== "whole-file" ||
        (entry.language !== undefined && typeof entry.language !== "string")
      )
        throw new Error(
          "invalid snippet entry: id, document, source and selection: whole-file required",
        );
      return entry as unknown as SnippetEntry;
    },
  );
  if (value.retired !== undefined && !Array.isArray(value.retired))
    throw new Error("retired must be an array");
  const retired = ((value.retired ?? []) as unknown[]).map(
    (entry): RetiredEntry => {
      if (
        !record(entry) ||
        typeof entry.id !== "string" ||
        !entry.id.trim() ||
        typeof entry.reason !== "string" ||
        !entry.reason.trim() ||
        (entry.replacement !== undefined &&
          typeof entry.replacement !== "string")
      )
        throw new Error("invalid retired entry: id and reason required");
      return entry as unknown as RetiredEntry;
    },
  );
  return { documents, snippets, retired };
}

export function validateManifest(
  manifest: Manifest,
  previous?: Manifest,
): Problem[] {
  const result: Problem[] = [];
  const fail = (message: string) =>
    result.push(problem("docs/manifest.yaml", message));
  const ids = new Set<string>();
  const paths = new Set<string>();
  const routes = new Set<string>();
  for (const document of manifest.documents) {
    if (ids.has(document.id)) fail(`duplicate document ID: ${document.id}`);
    ids.add(document.id);
    if (
      document.audience === "public" &&
      (document.state !== "current" ||
        !document.path.startsWith("docs/documentation/"))
    )
      fail(
        `public documentation must be current and live under docs/documentation/: ${document.id}`,
      );
    if (
      !validPath(document.path) ||
      !document.path.startsWith("docs/") ||
      !document.path.endsWith(".md")
    )
      fail(`invalid document path: ${document.path}`);
    if (paths.has(document.path))
      fail(`duplicate document path: ${document.path}`);
    paths.add(document.path);
    if (document.route !== undefined) {
      if (document.audience !== "public" || document.state !== "current")
        fail(`only current public documents may have routes: ${document.id}`);
      if (
        !/^\/[a-z0-9][a-z0-9/_-]*$/.test(document.route) ||
        document.route.includes("//") ||
        document.route.endsWith("/")
      )
        fail(`invalid public route: ${document.route}`);
      if (routes.has(document.route))
        fail(`duplicate public route: ${document.route}`);
      routes.add(document.route);
    }
  }
  const retired = new Set<string>();
  for (const entry of manifest.retired) {
    if (retired.has(entry.id) || ids.has(entry.id))
      fail(`duplicate or active retired ID: ${entry.id}`);
    retired.add(entry.id);
    if (entry.replacement && !ids.has(entry.replacement))
      fail(`unknown retirement replacement: ${entry.replacement}`);
  }
  for (const document of previous?.documents ?? []) {
    if (!ids.has(document.id) && !retired.has(document.id))
      fail(
        `removed document ID requires an explicit retirement: ${document.id}`,
      );
  }
  for (const entry of previous?.retired ?? []) {
    if (!retired.has(entry.id))
      fail(`retired document ID must remain reserved: ${entry.id}`);
  }
  const snippetIds = new Set<string>();
  for (const snippet of manifest.snippets) {
    if (snippetIds.has(snippet.id)) fail(`duplicate snippet ID: ${snippet.id}`);
    snippetIds.add(snippet.id);
    if (!ids.has(snippet.document))
      fail(`unknown snippet document: ${snippet.document}`);
    if (!validPath(snippet.source) || internalPath.test(snippet.source))
      fail(`invalid snippet source: ${snippet.source}`);
  }
  return result;
}

export function checkSnippets(root: string, manifest: Manifest): Problem[] {
  const result: Problem[] = [];
  const known = new Map(manifest.snippets.map((entry) => [entry.id, entry]));
  const used = new Set<string>();
  for (const document of manifest.documents) {
    const path = resolve(root, document.path);
    if (!existsSync(path)) continue;
    const nodes = treeOf(readFileSync(path, "utf8")).children;
    for (const [index, node] of nodes.entries()) {
      if (node.type !== "html") continue;
      const marker = /^<!--\s*docs:snippet\s+(\S+)\s*-->\s*$/.exec(node.value);
      if (!marker) continue;
      const entry = known.get(marker[1]);
      if (!entry || entry.document !== document.id) {
        result.push(
          problem(
            document.path,
            `unknown or wrongly owned snippet: ${marker[1]}`,
            node,
          ),
        );
        continue;
      }
      if (used.has(entry.id))
        result.push(
          problem(document.path, `snippet marker repeated: ${entry.id}`, node),
        );
      used.add(entry.id);
      const code = nodes[index + 1];
      if (code?.type !== "code") {
        result.push(
          problem(
            document.path,
            `snippet marker must be followed by a code fence: ${entry.id}`,
            node,
          ),
        );
        continue;
      }
      const source = resolve(root, entry.source);
      if (
        internalPath.test(entry.source) ||
        !contained(root, source) ||
        !existsSync(source) ||
        !statSync(source).isFile()
      ) {
        result.push(
          problem(
            document.path,
            `snippet source does not exist: ${entry.source}`,
            node,
          ),
        );
        continue;
      }
      const normalize = (value: string) =>
        value.replaceAll("\r\n", "\n").replace(/\n+$/, "");
      if (normalize(code.value) !== normalize(readFileSync(source, "utf8")))
        result.push(
          problem(
            document.path,
            `stale snippet ${entry.id}: differs from ${entry.source}`,
            node,
          ),
        );
      if (entry.language && code.lang !== entry.language)
        result.push(
          problem(
            document.path,
            `snippet ${entry.id} requires language ${entry.language}`,
            node,
          ),
        );
    }
  }
  for (const entry of manifest.snippets)
    if (!used.has(entry.id))
      result.push(
        problem("docs/manifest.yaml", `snippet has no marker: ${entry.id}`),
      );
  return result;
}

function git(root: string, args: string[]): string {
  const result = Bun.spawnSync(["git", ...args], { cwd: root });
  if (result.exitCode !== 0)
    throw new Error(result.stderr.toString().trim() || `git ${args[0]} failed`);
  return result.stdout.toString();
}
export function maintainedMarkdown(root: string): string[] {
  return [
    ...new Set(
      git(root, [
        "ls-files",
        "--cached",
        "--others",
        "--exclude-standard",
        "-z",
      ]).split("\0"),
    ),
  ]
    .filter(
      (path) =>
        path.endsWith(".md") &&
        !internalPath.test(path) &&
        existsSync(resolve(root, path)),
    )
    .sort();
}
function matchesTrack(path: string, track: string): boolean {
  if (path === track || path.startsWith(`${track.replace(/\/$/, "")}/`))
    return true;
  return new Bun.Glob(track).match(path);
}

/** Follow real Markdown links from the documentation index, independently of publication routes. */
export function reachableDocuments(
  root: string,
  manifest: Manifest,
): Set<string> {
  const paths = new Set(manifest.documents.map((entry) => entry.path));
  const visited = new Set<string>();
  const pending = paths.has("docs/README.md") ? ["docs/README.md"] : [];
  while (pending.length) {
    const path = pending.pop();
    if (!path || visited.has(path) || !existsSync(resolve(root, path)))
      continue;
    visited.add(path);
    const tree = treeOf(readFileSync(resolve(root, path), "utf8"));
    const definitions = new Map<string, string>();
    walk(tree, (node) => {
      if (node.type === "definition")
        definitions.set(node.identifier.toLowerCase(), node.url);
    });
    walk(tree, (node) => {
      const url =
        node.type === "link"
          ? node.url
          : node.type === "linkReference"
            ? definitions.get(node.identifier.toLowerCase())
            : undefined;
      if (!url || external(url)) return;
      let target: string;
      try {
        target = decodeURIComponent(url.split("#")[0]);
      } catch {
        return;
      }
      if (!target) return;
      let absolute = target.startsWith("/")
        ? resolve(root, `.${target}`)
        : resolve(root, dirname(path), target);
      if (existsSync(absolute) && statSync(absolute).isDirectory())
        absolute = resolve(absolute, "README.md");
      const next = relative(root, absolute).replaceAll("\\", "/");
      if (paths.has(next) && !visited.has(next)) pending.push(next);
    });
  }
  return visited;
}

export function validateRepository(options: RepositoryOptions): CheckResult {
  const root = resolve(options.root);
  const manifestPath = options.manifestPath ?? "docs/manifest.yaml";
  const files = maintainedMarkdown(root);
  const problems: Problem[] = [];
  const impacted: string[] = [];
  let manifest: Manifest;
  try {
    manifest = parseManifest(readFileSync(resolve(root, manifestPath), "utf8"));
  } catch (error) {
    return {
      files,
      impacted,
      problems: [
        problem(
          manifestPath,
          error instanceof Error ? error.message : String(error),
        ),
      ],
    };
  }
  let previous: Manifest | undefined;
  const base =
    options.base ??
    (Bun.spawnSync(["git", "rev-parse", "--verify", "HEAD"], { cwd: root })
      .exitCode === 0
      ? "HEAD"
      : undefined);
  if (base) {
    // A base predating the manifest is a legitimate bootstrap, not an implicit retirement.
    const baseFiles = git(root, ["ls-tree", "-r", "--name-only", base]).split(
      "\n",
    );
    if (baseFiles.includes(manifestPath))
      previous = parseManifest(git(root, ["show", `${base}:${manifestPath}`]));
  }
  // Default runs enforce local retirement without printing source-review noise.
  if (options.base) {
    const changed = [
      ...new Set([
        ...git(root, [
          "diff",
          "--no-renames",
          "--name-only",
          options.base,
          "--",
        ]).split("\n"),
        ...git(root, ["ls-files", "--others", "--exclude-standard"]).split(
          "\n",
        ),
      ]),
    ].filter(Boolean);
    for (const document of manifest.documents)
      if (
        changed.some((path) =>
          (document.tracks ?? []).some((track) => matchesTrack(path, track)),
        )
      )
        impacted.push(document.id);
  }
  problems.push(...validateManifest(manifest, previous));
  const entries = new Map(
    manifest.documents.map((entry) => [entry.path, entry]),
  );
  const scripts = JSON.parse(
    readFileSync(resolve(root, "package.json"), "utf8"),
  ) as { scripts?: Record<string, string> };
  for (const entry of manifest.documents) {
    if (!files.includes(entry.path))
      problems.push(
        problem(
          manifestPath,
          `document does not exist or is ignored: ${entry.path}`,
        ),
      );
    for (const check of entry.checks ?? []) {
      const key = check.replace(/^bun run\s+/, "").split(/\s/)[0];
      if (!scripts.scripts?.[key])
        problems.push(
          problem(
            manifestPath,
            `unknown package check ${check} for ${entry.id}`,
          ),
        );
    }
    for (const evidence of entry.evidence ?? [])
      if (!validPath(evidence) || !existsSync(resolve(root, evidence)))
        problems.push(
          problem(
            manifestPath,
            `missing evidence for ${entry.id}: ${evidence}`,
          ),
        );
  }
  for (const file of files) {
    if (file.startsWith("docs/") && !entries.has(file))
      problems.push(problem(manifestPath, `unindexed document: ${file}`));
    // A pack keeps its release notes beside its manifest.
    const packChangelog =
      file.endsWith("/CHANGELOG.md") &&
      existsSync(resolve(root, dirname(file), "dryv.pack.yaml"));
    if (
      !packChangelog &&
      !file.startsWith("docs/") &&
      !file.startsWith(".github/") &&
      !/^(?:README|AGENTS|CLAUDE|CONTRIBUTING)\.md$/.test(file) &&
      !/(?:^|\/)(?:README|AGENTS|CLAUDE)\.md$/.test(file)
    )
      problems.push(
        problem(
          file,
          "Markdown belongs in docs/ or a package README; review this placement",
        ),
      );
    const entry = entries.get(file);
    problems.push(
      ...checkMarkdown(root, file, readFileSync(resolve(root, file), "utf8"), {
        publicCurrent:
          entry?.audience === "public" && entry.state === "current",
        historical:
          entry?.state === "historical" || entry?.state === "superseded",
      }),
    );
  }
  problems.push(...checkSnippets(root, manifest));
  const reachable = reachableDocuments(root, manifest);
  for (const entry of manifest.documents) {
    if (
      !reachable.has(entry.path) &&
      entry.audience === "public" &&
      entry.state === "current"
    )
      problems.push(
        problem(
          manifestPath,
          `current public document is unreachable from docs/README.md: ${entry.path}`,
        ),
      );
  }
  return { files, problems, impacted };
}

if (import.meta.main) {
  try {
    const args = process.argv.slice(2);
    const option = (name: string): string | undefined => {
      const index = args.indexOf(name);
      if (index < 0) return undefined;
      if (!args[index + 1] || args[index + 1].startsWith("--"))
        throw new Error(`${name} requires a value`);
      return args[index + 1];
    };
    for (let i = 0; i < args.length; i += 2)
      if (!["--base", "--manifest"].includes(args[i]))
        throw new Error(`unknown option: ${args[i]}`);
    const result = validateRepository({
      root: resolve(import.meta.dir, "../../.."),
      base: option("--base"),
      manifestPath: option("--manifest"),
    });
    for (const item of result.problems)
      console.log(
        `${item.file}${item.line ? `:${item.line}` : ""}: ${item.severity}: ${item.message}`,
      );
    for (const id of result.impacted)
      console.log(`review after tracked source changes: ${id}`);
    const errors = result.problems.filter(
      (item) => item.severity === "error",
    ).length;
    console.log(
      `checked ${result.files.length} Markdown files, ${errors} error(s), ${result.problems.length - errors} warning(s)`,
    );
    process.exitCode = errors ? 1 : 0;
  } catch (error) {
    console.error(error instanceof Error ? error.message : String(error));
    process.exitCode = 1;
  }
}
