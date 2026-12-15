import type { ResolvedAction } from "./api.ts";
import type { Diagnostic } from "./foundation.ts";

export interface DeveloperWorkspaceFile {
  readonly kind: "text" | "binary";
  readonly path: string;
  readonly content: string | Uint8Array;
}

export interface PackDeveloperRequestInput {
  readonly requestId: string;
  readonly files: readonly DeveloperWorkspaceFile[];
  readonly packRoot?: string;
  readonly scenario?: string;
}

export interface PackDeveloperPlugin {
  readonly name: string;
  readonly version: string | null;
  readonly extensions: readonly string[];
}

export interface PackDeveloperResource {
  readonly path: string;
  readonly outputPath: string;
  readonly template: string | null;
  readonly mode: "raw" | "rendered";
  readonly renderer: string | null;
  readonly rendererExtension: string | null;
  readonly kind: "text" | "binary";
  readonly ownership: "managed" | "scaffold";
  readonly byteLength: number;
}

export interface PackDeveloperIgnoredResource {
  readonly path: string;
  readonly reason: string;
}

export interface PackDeveloperSelection {
  readonly key: string;
  readonly subject: string;
  readonly scope: string;
  readonly templates: readonly string[];
  readonly contextRoots: readonly string[];
  readonly subjects: readonly {
    readonly ref: string;
    readonly matched: boolean;
    readonly failedPredicate: string | null;
  }[];
}

export interface PackDeveloperResult {
  readonly requestId: string;
  readonly valid: boolean;
  readonly packKey: string | null;
  readonly scenario: string;
  readonly source: string | null;
  readonly fileCount: number;
  readonly rawFileCount: number;
  readonly renderedFileCount: number;
  readonly ignoredFileCount: number;
  readonly plannedArtifactCount: number;
  readonly sourceByteCount: number;
  readonly resources: readonly PackDeveloperResource[];
  readonly ignoredResources: readonly PackDeveloperIgnoredResource[];
  readonly plugins: readonly PackDeveloperPlugin[];
  readonly executables: readonly string[];
  readonly selections: readonly PackDeveloperSelection[];
  readonly diagnostics: readonly Diagnostic[];
}

export interface PackDeveloperArtifact {
  readonly id: string;
  readonly path: string;
  readonly kind: "text" | "binary";
  readonly ownership: "managed" | "scaffold";
  readonly content: string;
  readonly encoding: "text" | "base64";
  readonly pack: string;
  readonly artifact: string;
  readonly role: string;
}

export interface PackDeveloperTestResult extends PackDeveloperResult {
  readonly generatedArtifactCount: number;
  readonly resolvedActionCount: number;
  readonly artifacts: readonly PackDeveloperArtifact[];
  readonly actions: readonly ResolvedAction[];
}

export interface AuthorDeveloperResult {
  readonly requestId: string;
  readonly valid: boolean;
  readonly authorId: string | null;
  readonly version: string | null;
  readonly manifestVersion: number | null;
  readonly language: string | null;
  readonly languageExtensions: readonly string[];
  readonly authorEcosystem: string | null;
  readonly authorPackage: string | null;
  readonly authorVersionRange: string | null;
  readonly compilerEcosystem: string | null;
  readonly compilerPackage: string | null;
  readonly compilerVersion: string | null;
  readonly compilerExecutable: string | null;
  readonly compilerAuthorCompatibility: string | null;
  readonly authoringProtocolVersions: readonly string[];
  readonly runtimeIRVersions: readonly string[];
  readonly executionTransport: string | null;
  readonly executionFraming: string | null;
  readonly projectRuntimeRequired: boolean | null;
  readonly projectRuntimeDiscovery: string | null;
  readonly streaming: boolean | null;
  readonly batching: boolean | null;
  readonly sourceLocations: boolean | null;
  readonly diagnostics: readonly Diagnostic[];
}

export interface AuthorDeveloperTestResult {
  readonly requestId: string;
  readonly valid: boolean;
  readonly scenario: string;
  readonly expectedDigest: string;
  readonly actualDigest: string;
  readonly diagnostics: readonly Diagnostic[];
}
