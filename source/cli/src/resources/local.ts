import { realpath } from "node:fs/promises";
import path from "node:path";

import {
  LocalPackProvenance,
  type LocalPackSource,
  type PackResolveRequest,
  ResolvedPackResource,
} from "./contracts.ts";
import {
  collectResourceDirectory,
  type ResourceLimits,
  resolveDeclaredPath,
} from "./files.ts";

export async function resolveLocalPack(
  projectRootInput: string,
  request: PackResolveRequest & { readonly source: LocalPackSource },
  limits: ResourceLimits = {},
): Promise<ResolvedPackResource> {
  const projectRoot = await realpath(projectRootInput);
  const packRoot = resolveDeclaredPath(
    projectRoot,
    request.source.path,
    "local pack path",
  );
  const resolvedPackRoot = await realpath(packRoot);
  const relative = path.relative(projectRoot, resolvedPackRoot);
  if (
    relative === ".." ||
    relative.startsWith(`..${path.sep}`) ||
    path.isAbsolute(relative)
  ) {
    throw new TypeError("local pack path resolves outside the project root");
  }

  const collected = await collectResourceDirectory(resolvedPackRoot, limits);
  const provenance = new LocalPackProvenance(
    request.source.path,
    collected.contentDigest,
  );
  return new ResolvedPackResource(
    request.requestId,
    request.pack,
    collected.files,
    collected.contentDigest,
    provenance,
  );
}
