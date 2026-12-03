import { createHash } from "node:crypto";

import YAML from "yaml";
import { VirtualFile } from "#root/src/contracts/foundation.js";
import type { WorkspaceSnapshot } from "#root/src/workspace/loader.js";
import {
  GitPackSource,
  LocalPackSource,
  PackagePackSource,
  PackResolveRequest,
  type PackSource,
} from "./contracts.ts";
import { PackResourceResolver } from "./resolver.ts";

const USAGE_VERSION = "dryv/v1alpha1" as const;
const MATERIALIZED_PACK_ROOT = ".dryv/materialized/packs" as const;

type BoundaryObject = Record<string, unknown>;

export class MaterializedPack {
  readonly pack: string;
  readonly sourceType: "git" | "package";
  readonly path: string;
  readonly contentDigest: string;

  constructor(
    pack: string,
    sourceType: "git" | "package",
    path: string,
    contentDigest: string,
  ) {
    this.pack = pack;
    this.sourceType = sourceType;
    this.path = path;
    this.contentDigest = contentDigest;
    Object.freeze(this);
  }
}

export class PackMaterializationResult {
  readonly files: readonly VirtualFile[];
  readonly packs: readonly MaterializedPack[];

  constructor(
    files: readonly VirtualFile[],
    packs: readonly MaterializedPack[],
  ) {
    this.files = Object.freeze([...files]);
    this.packs = Object.freeze([...packs]);
    Object.freeze(this);
  }
}

function boundaryObject(value: unknown, field: string): BoundaryObject {
  if (typeof value !== "object" || value === null || Array.isArray(value)) {
    throw new TypeError(`${field} must be an object`);
  }
  return value as BoundaryObject;
}

function requiredText(value: unknown, field: string): string {
  if (typeof value !== "string" || value.trim() === "") {
    throw new TypeError(`${field} must be a non-empty string`);
  }
  return value;
}

function optionalText(value: unknown, field: string): string | undefined {
  if (value === undefined || value === null) return undefined;
  return requiredText(value, field);
}

function parsePackSource(name: string, sourceValue: unknown): PackSource {
  const source = boundaryObject(sourceValue, `sources.packs.${name}`);
  if (typeof source.path === "string") {
    return new LocalPackSource(
      requiredText(source.path, `sources.packs.${name}.path`),
    );
  }
  if (typeof source.package === "string" || typeof source.name === "string") {
    const configuredName =
      typeof source.package === "string" ? source.package : source.name;
    const packageName = requiredText(
      configuredName,
      `sources.packs.${name}.package`,
    );
    return new PackagePackSource(
      packageName,
      optionalText(source.version, `sources.packs.${name}.version`),
    );
  }
  if (typeof source.repository === "string") {
    return new GitPackSource(
      requiredText(source.repository, `sources.packs.${name}.repository`),
      requiredText(source.ref, `sources.packs.${name}.ref`),
      optionalText(source.root, `sources.packs.${name}.root`),
    );
  }
  throw new TypeError(
    `sources.packs.${name} must declare a local path, Git repository, or package`,
  );
}

function materializedPackPath(pack: string): string {
  const digest = createHash("sha256").update(pack, "utf8").digest("hex");
  return `${MATERIALIZED_PACK_ROOT}/${digest}`;
}

function materializationRequestId(pack: string): string {
  const digest = createHash("sha256")
    .update(`dryv.pack.materialize\0${pack}`, "utf8")
    .digest("hex");
  return `pack-${digest.slice(0, 24)}`;
}

function usageFile(snapshot: WorkspaceSnapshot): VirtualFile | null {
  return snapshot.files.find((file) => file.path === "dryv.yaml") ?? null;
}

function activatedPackPaths(
  document: BoundaryObject,
  sourceName: string,
): string[] {
  if (document.packs === undefined) return [];
  const activations = boundaryObject(document.packs, "packs");
  const reference = `#/sources/packs/${sourceName}`;
  const paths: string[] = [];
  for (const [name, raw] of Object.entries(activations)) {
    const activation = boundaryObject(raw, `packs.${name}`);
    if (activation.source === undefined) continue;
    const source = boundaryObject(activation.source, `packs.${name}.source`);
    if (source.$ref !== reference) continue;
    if (typeof source.path !== "string" || source.path.length === 0) {
      paths.push("");
    } else {
      paths.push(source.path.replace(/\/$/, ""));
    }
  }
  return paths;
}

function pathIsWithin(candidate: string, root: string): boolean {
  return root === "" || candidate === root || candidate.startsWith(`${root}/`);
}

export async function materializeUsagePacks(
  snapshot: WorkspaceSnapshot,
): Promise<PackMaterializationResult> {
  const entrypoint = usageFile(snapshot);
  if (entrypoint === null)
    return new PackMaterializationResult(snapshot.files, []);

  const parsed = YAML.parse(entrypoint.content);
  const document = boundaryObject(parsed, "dryv.yaml");
  if (document.version !== USAGE_VERSION) {
    return new PackMaterializationResult(snapshot.files, []);
  }

  const sources = boundaryObject(document.sources, "sources");
  const packs = boundaryObject(sources.packs, "sources.packs");

  // Resolve all remote packs concurrently, then record them in sorted order.
  const remote = Object.keys(packs)
    .sort()
    .flatMap((pack) => {
      const source = parsePackSource(pack, packs[pack]);
      return source.type === "local" ? [] : [{ pack, source }];
    });
  const resolver = new PackResourceResolver(snapshot.root, {
    git: { requirePackManifest: false },
  });
  const materializedFiles: VirtualFile[] = [];
  const materializedPacks: MaterializedPack[] = [];
  const occupiedPaths = new Set(snapshot.files.map((file) => file.path));

  const resolutions = await Promise.all(
    remote.map(({ pack, source }) =>
      resolver.resolve(
        new PackResolveRequest(materializationRequestId(pack), pack, source),
      ),
    ),
  );

  for (const [index, { pack, source }] of remote.entries()) {
    const resolved = resolutions[index];
    if (resolved === undefined)
      throw new TypeError(`pack '${pack}' was not resolved`);
    const root = materializedPackPath(pack);
    const activePaths = activatedPackPaths(document, pack);

    for (const file of resolved.files) {
      if (file.kind !== "text") {
        if (
          !activePaths.some((activePath) => pathIsWithin(file.path, activePath))
        )
          continue;
        throw new TypeError(
          `pack '${pack}' contains binary resource '${file.path}', but Engine request materialization currently supports text pack resources only`,
        );
      }
      const path = `${root}/${file.path}`;
      if (occupiedPaths.has(path)) {
        throw new TypeError(
          `materialized pack resource collides with workspace path: ${path}`,
        );
      }
      occupiedPaths.add(path);
      materializedFiles.push(new VirtualFile(path, file.content));
    }

    packs[pack] = { path: root };
    materializedPacks.push(
      new MaterializedPack(pack, source.type, root, resolved.contentDigest),
    );
  }

  if (materializedPacks.length === 0) {
    return new PackMaterializationResult(snapshot.files, []);
  }

  const projectedUsage = new VirtualFile(
    "dryv.yaml",
    YAML.stringify(document, { indent: 2 }),
  );
  const files = snapshot.files.map((file) =>
    file.path === "dryv.yaml" ? projectedUsage : file,
  );
  files.push(...materializedFiles);
  return new PackMaterializationResult(files, materializedPacks);
}
