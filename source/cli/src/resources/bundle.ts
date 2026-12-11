import { createHash } from "node:crypto";

import { Uint8ArrayReader, Uint8ArrayWriter, ZipWriter } from "@zip.js/zip.js";

import {
  GitPackProvenance,
  LocalPackProvenance,
  type PackProvenance,
  type ResolvedPackResource,
  type ResourceFile,
} from "./contracts.ts";
import { normalizeDeclaredRelativePath } from "./files.ts";

export const RESOURCE_BUNDLE_VERSION = "dryv.resource-bundle/v1alpha1" as const;
export const RESOURCE_BUNDLE_MEDIA_TYPE =
  "application/vnd.dryv.resource-bundle+zip" as const;
export const RESOURCE_BUNDLE_MANIFEST_PATH = "dryv.bundle.json" as const;

const RESOURCE_FILES_ROOT = "files" as const;
const ZIP_TIMESTAMP = new Date("1980-01-01T00:00:00.000Z");
const TEXT_ENCODER = new TextEncoder();

export class ResourceBundleFile {
  readonly path: string;
  readonly archivePath: string;
  readonly kind: ResourceFile["kind"];
  readonly sha256: string;
  readonly size: number;

  constructor(file: ResourceFile) {
    const parts = normalizeDeclaredRelativePath(
      file.path,
      "resource file path",
    );
    const canonicalPath = parts.join("/");
    if (canonicalPath !== file.path) {
      throw new TypeError(`resource file path must be canonical: ${file.path}`);
    }
    if (file.size < 0 || !Number.isSafeInteger(file.size)) {
      throw new TypeError(
        `resource file size must be a non-negative safe integer: ${file.path}`,
      );
    }
    this.path = file.path;
    this.archivePath = `${RESOURCE_FILES_ROOT}/${file.path}`;
    this.kind = file.kind;
    this.sha256 = file.sha256;
    this.size = file.size;
    Object.freeze(this);
  }
}

export class ResourceBundleManifest {
  readonly version = RESOURCE_BUNDLE_VERSION;
  readonly kind = "pack" as const;
  readonly requestId: string;
  readonly pack: string;
  readonly contentDigest: string;
  readonly files: readonly ResourceBundleFile[];
  readonly provenance: PackProvenance;

  constructor(resource: ResolvedPackResource) {
    this.requestId = resource.requestId;
    this.pack = resource.pack;
    this.contentDigest = resource.contentDigest;
    this.files = Object.freeze(
      resource.files.map((file) => new ResourceBundleFile(file)),
    );
    this.provenance = resource.provenance;
    Object.freeze(this);
  }
}

export class ResourceBundle {
  readonly mediaType = RESOURCE_BUNDLE_MEDIA_TYPE;
  readonly manifest: ResourceBundleManifest;
  readonly byteLength: number;
  readonly #bytes: Uint8Array;

  constructor(manifest: ResourceBundleManifest, bytes: Uint8Array) {
    this.manifest = manifest;
    this.#bytes = Uint8Array.from(bytes);
    this.byteLength = this.#bytes.byteLength;
    Object.freeze(this);
  }

  toUint8Array(): Uint8Array {
    return Uint8Array.from(this.#bytes);
  }
}

interface LocalProvenanceWire {
  readonly provider: "client.local";
  readonly path: string;
  readonly contentDigest: string;
}

interface GitProvenanceWire {
  readonly provider: "client.git-native";
  readonly repository: string;
  readonly requestedRevision: string | null;
  readonly resolvedRevision: string;
  readonly path: string | null;
  readonly contentDigest: string;
}

type ProvenanceWire = LocalProvenanceWire | GitProvenanceWire;

interface ResourceBundleFileWire {
  readonly path: string;
  readonly archivePath: string;
  readonly kind: ResourceFile["kind"];
  readonly sha256: string;
  readonly size: number;
}

interface ResourceBundleManifestWire {
  readonly version: typeof RESOURCE_BUNDLE_VERSION;
  readonly kind: "pack";
  readonly requestId: string;
  readonly pack: string;
  readonly contentDigest: string;
  readonly files: readonly ResourceBundleFileWire[];
  readonly provenance: ProvenanceWire;
}

function provenanceWire(provenance: PackProvenance): ProvenanceWire {
  if (provenance instanceof LocalPackProvenance) {
    return {
      provider: provenance.provider,
      path: provenance.path,
      contentDigest: provenance.contentDigest,
    };
  }
  if (provenance instanceof GitPackProvenance) {
    return {
      provider: provenance.provider,
      repository: provenance.repository,
      requestedRevision: provenance.requestedRevision,
      resolvedRevision: provenance.resolvedRevision,
      path: provenance.path,
      contentDigest: provenance.contentDigest,
    };
  }
  throw new TypeError("unsupported pack provenance");
}

function manifestWire(
  manifest: ResourceBundleManifest,
): ResourceBundleManifestWire {
  return {
    version: manifest.version,
    kind: manifest.kind,
    requestId: manifest.requestId,
    pack: manifest.pack,
    contentDigest: manifest.contentDigest,
    files: manifest.files.map((file) => ({
      path: file.path,
      archivePath: file.archivePath,
      kind: file.kind,
      sha256: file.sha256,
      size: file.size,
    })),
    provenance: provenanceWire(manifest.provenance),
  };
}

export function encodeResourceBundleManifest(
  manifest: ResourceBundleManifest,
): string {
  return JSON.stringify(manifestWire(manifest));
}

function resourceBytes(file: ResourceFile): Uint8Array {
  return file.kind === "text"
    ? TEXT_ENCODER.encode(file.content)
    : Uint8Array.from(file.content);
}

function sha256(bytes: Uint8Array): string {
  return `sha256:${createHash("sha256").update(bytes).digest("hex")}`;
}

function verifiedResourceBytes(file: ResourceFile): Uint8Array {
  const bytes = resourceBytes(file);
  if (bytes.byteLength !== file.size) {
    throw new TypeError(
      `resource file size changed while bundling: ${file.path}`,
    );
  }
  if (sha256(bytes) !== file.sha256) {
    throw new TypeError(
      `resource file digest changed while bundling: ${file.path}`,
    );
  }
  return bytes;
}

export async function createResolvedPackBundle(
  resource: ResolvedPackResource,
): Promise<ResourceBundle> {
  const manifest = new ResourceBundleManifest(resource);
  const writer = new ZipWriter(new Uint8ArrayWriter(), {
    useWebWorkers: false,
    level: 6,
  });

  const archiveOptions = {
    lastModDate: ZIP_TIMESTAMP,
    extendedTimestamp: false,
    ntfsTimestamp: false,
    useWebWorkers: false,
    level: 6,
  } as const;

  try {
    await writer.add(
      RESOURCE_BUNDLE_MANIFEST_PATH,
      new Uint8ArrayReader(
        TEXT_ENCODER.encode(encodeResourceBundleManifest(manifest)),
      ),
      archiveOptions,
    );

    const filesByPath = new Map(
      resource.files.map((file) => [file.path, file]),
    );
    for (const descriptor of manifest.files) {
      const file = filesByPath.get(descriptor.path);
      if (file === undefined) {
        throw new TypeError(
          `resource file disappeared while bundling: ${descriptor.path}`,
        );
      }
      await writer.add(
        descriptor.archivePath,
        new Uint8ArrayReader(verifiedResourceBytes(file)),
        archiveOptions,
      );
    }

    const bytes = await writer.close();
    return new ResourceBundle(manifest, bytes);
  } catch (error: unknown) {
    try {
      await writer.close();
    } catch {
      // Preserve the original bundling failure.
    }
    throw error;
  }
}
