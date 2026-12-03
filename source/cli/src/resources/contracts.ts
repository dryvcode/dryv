export type ResourceFileKind = "text" | "binary";
export type PackSourceType = "local" | "git" | "package";

function requireText(value: string, field: string): string {
  if (!value.trim()) throw new TypeError(`${field} must not be empty`);
  return value;
}

export class LocalPackSource {
  readonly type = "local" as const;
  readonly path: string;

  constructor(path: string) {
    this.path = requireText(path, "local pack path");
    Object.freeze(this);
  }
}

export class GitPackSource {
  readonly type = "git" as const;
  readonly repository: string;
  readonly revision?: string;
  readonly path?: string;

  constructor(repository: string, revision?: string, path?: string) {
    this.repository = requireText(repository, "git repository");
    try {
      const parsed = new URL(this.repository);
      if (
        (parsed.protocol === "http:" || parsed.protocol === "https:") &&
        (parsed.username || parsed.password)
      ) {
        throw new TypeError(
          "git repository URLs must not embed credentials; use normal Git credential helpers",
        );
      }
    } catch (error: unknown) {
      if (
        error instanceof TypeError &&
        error.message.includes("must not embed credentials")
      )
        throw error;
      // SCP-style SSH references such as git@github.com:org/repo.git are valid Git sources.
    }
    if (revision !== undefined)
      this.revision = requireText(revision, "git revision");
    if (path !== undefined) this.path = requireText(path, "git pack path");
    Object.freeze(this);
  }
}

export class PackagePackSource {
  readonly type = "package" as const;
  readonly name: string;
  readonly version?: string;

  constructor(name: string, version?: string) {
    this.name = requireText(name, "package name");
    if (version !== undefined)
      this.version = requireText(version, "package version");
    Object.freeze(this);
  }
}

export type PackSource = LocalPackSource | GitPackSource | PackagePackSource;

export class PackResolveRequest {
  readonly requestId: string;
  readonly pack: string;
  readonly source: PackSource;

  constructor(requestId: string, pack: string, source: PackSource) {
    this.requestId = requireText(requestId, "requestId");
    this.pack = requireText(pack, "pack");
    this.source = source;
    Object.freeze(this);
  }
}

export class TextResourceFile {
  readonly kind = "text" as const;
  readonly path: string;
  readonly content: string;
  readonly sha256: string;
  readonly size: number;

  constructor(path: string, content: string, sha256: string, size: number) {
    this.path = path;
    this.content = content;
    this.sha256 = sha256;
    this.size = size;
    Object.freeze(this);
  }
}

export class BinaryResourceFile {
  readonly kind = "binary" as const;
  readonly path: string;
  readonly content: Uint8Array;
  readonly sha256: string;
  readonly size: number;

  constructor(path: string, content: Uint8Array, sha256: string, size: number) {
    this.path = path;
    this.content = Uint8Array.from(content);
    this.sha256 = sha256;
    this.size = size;
  }
}

export type ResourceFile = TextResourceFile | BinaryResourceFile;

export class LocalPackProvenance {
  readonly provider = "client.local" as const;
  readonly path: string;
  readonly contentDigest: string;

  constructor(path: string, contentDigest: string) {
    this.path = path;
    this.contentDigest = contentDigest;
    Object.freeze(this);
  }
}

export class GitPackProvenance {
  readonly provider = "client.git-native" as const;
  readonly repository: string;
  readonly requestedRevision: string | null;
  readonly resolvedRevision: string;
  readonly path: string | null;
  readonly contentDigest: string;

  constructor(
    repository: string,
    requestedRevision: string | null,
    resolvedRevision: string,
    path: string | null,
    contentDigest: string,
  ) {
    this.repository = repository;
    this.requestedRevision = requestedRevision;
    this.resolvedRevision = resolvedRevision;
    this.path = path;
    this.contentDigest = contentDigest;
    Object.freeze(this);
  }
}

export class PackagePackProvenance {
  readonly provider = "client.platform-registry" as const;
  readonly name: string;
  readonly version: string;
  readonly archiveUrl: string;
  readonly contentDigest: string;

  constructor(
    name: string,
    version: string,
    archiveUrl: string,
    contentDigest: string,
  ) {
    this.name = name;
    this.version = version;
    this.archiveUrl = archiveUrl;
    this.contentDigest = contentDigest;
    Object.freeze(this);
  }
}

export type PackProvenance =
  | LocalPackProvenance
  | GitPackProvenance
  | PackagePackProvenance;

export class ResolvedPackResource {
  readonly requestId: string;
  readonly pack: string;
  readonly files: readonly ResourceFile[];
  readonly contentDigest: string;
  readonly provenance: PackProvenance;

  constructor(
    requestId: string,
    pack: string,
    files: readonly ResourceFile[],
    contentDigest: string,
    provenance: PackProvenance,
  ) {
    this.requestId = requestId;
    this.pack = pack;
    this.files = Object.freeze([...files]);
    this.contentDigest = contentDigest;
    this.provenance = provenance;
    Object.freeze(this);
  }
}
