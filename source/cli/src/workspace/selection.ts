import YAML from "yaml";
import { VirtualFile } from "#root/src/contracts/foundation.js";
import { WorkspaceSnapshot } from "./loader.ts";

export interface BuildSelection {
  readonly apps: readonly string[];
  readonly packs: readonly string[];
  readonly stores: readonly string[];
  readonly with_dependencies: boolean;
}

/** Encode per-run generation controls into the virtual usage document; never edit dryv.yaml. */
export function withBuildSelection(
  snapshot: WorkspaceSnapshot,
  selection: BuildSelection,
): WorkspaceSnapshot {
  if (
    !selection.apps.length &&
    !selection.packs.length &&
    !selection.stores.length &&
    !selection.with_dependencies
  )
    return snapshot;
  const files = snapshot.files.map((file) => {
    if (file.path !== "dryv.yaml") return file;
    const parsed: unknown = YAML.parse(file.content);
    if (typeof parsed !== "object" || parsed === null || Array.isArray(parsed))
      throw new TypeError("dryv.yaml must contain a mapping");
    // This is an encoding boundary. Engine parses and validates the complete usage contract.
    const document = parsed as Record<string, unknown>;
    const build = document.build;
    if (
      build !== undefined &&
      (typeof build !== "object" || build === null || Array.isArray(build))
    )
      throw new TypeError("build must contain a mapping");
    return new VirtualFile(
      file.path,
      JSON.stringify({
        ...document,
        build: { ...(build as object), selection },
      }),
    );
  });
  return new WorkspaceSnapshot(
    snapshot.root,
    files,
    snapshot.source,
    snapshot.skipped,
    files.reduce((size, file) => size + Buffer.byteLength(file.content), 0),
  );
}
