import { createHash } from "node:crypto";
import { mkdir, readFile, rename, unlink, writeFile } from "node:fs/promises";
import path from "node:path";
import { generationEvidencePayload } from "#root/src/api/protocol/evidence.js";
import { parseGenerationEvidence } from "#root/src/api/protocol/parsers.js";
import { GenerationEvidence } from "#root/src/contracts/api.js";
import type {
  GeneratedArtifact,
  TraceReference,
} from "#root/src/contracts/foundation.js";
import type { ArtifactChange, CurrentArtifactContent } from "./artifacts.ts";
import { resolveSafeProjectPath } from "./artifacts.ts";
import {
  autoCleanProject,
  projectStatePath,
  STORAGE_POLICY,
  touchProjectState,
} from "./storage.ts";

export const GENERATION_STATE_VERSION =
  "dryv.generation-state/v1alpha1" as const;
export const SAVED_PLAN_VERSION = "dryv.saved-plan/v1alpha1" as const;
export const APPLY_JOURNAL_VERSION = "dryv.apply-journal/v1alpha1" as const;

export const GENERATION_STATE_RETENTION = Object.freeze({
  runs: STORAGE_POLICY.runs,
  plans: STORAGE_POLICY.plans,
  journals: STORAGE_POLICY.journals,
  logs: STORAGE_POLICY.logs,
});

const DIGEST_PATTERN = /^sha256:[a-f0-9]{64}$/;
const PORTABLE_PATH_PATTERN = /^(?!\/)(?!.*(?:^|\/)\.\.(?:\/|$))(?!.*\\).+$/;
const STATE_ID_PATTERN = /^[A-Za-z0-9][A-Za-z0-9._:-]*$/;

export interface GenerationEvidenceSnapshot {
  readonly requestId: string;
  readonly artifactCount: number;
  readonly diagnostics: number;
  readonly evidence: GenerationEvidence | null;
}

export interface AppliedArtifactReceipt {
  readonly id: string;
  readonly path: string;
  readonly action: "write" | "delete";
  readonly ownership: "managed";
  readonly pack: string | null;
  readonly artifact: string | null;
  readonly role: string | null;
  readonly expectedCurrentDigest: string;
  readonly appliedDigest: string;
}

export interface LastAppliedReceipt {
  readonly version: typeof GENERATION_STATE_VERSION;
  readonly runId: string;
  readonly appliedAt: string;
  readonly evidence: GenerationEvidenceSnapshot | null;
  readonly artifacts: readonly AppliedArtifactReceipt[];
}

export interface SavedPlanArtifact {
  readonly id: string;
  readonly path: string;
  readonly action: "write" | "delete";
  readonly kind: "text" | "binary" | "delete";
  readonly ownership: "managed";
  readonly pack: string | null;
  readonly artifact: string | null;
  readonly role: string | null;
  readonly expectedCurrentDigest: string;
  readonly desiredDigest: string;
  readonly blobDigest: string | null;
  readonly trace: readonly TraceReferenceShape[];
}

export interface SavedPlanBundle {
  readonly version: typeof SAVED_PLAN_VERSION;
  readonly planId: string;
  readonly createdAt: string;
  readonly evidence: GenerationEvidenceSnapshot;
  readonly artifacts: readonly SavedPlanArtifact[];
}

export interface JournalEntry {
  readonly id: string;
  readonly path: string;
  readonly action: "write" | "delete";
  readonly previousKind: "text" | "binary" | "missing";
  readonly previousDigest: string;
  readonly previousBlobDigest: string | null;
}

export interface ApplyJournal {
  readonly version: typeof APPLY_JOURNAL_VERSION;
  readonly runId: string;
  readonly createdAt: string;
  readonly entries: readonly JournalEntry[];
}

export interface TraceReferenceShape {
  readonly kind: string;
  readonly id: string;
  readonly reason: string | null;
}

export function contentDigest(value: CurrentArtifactContent): string {
  if (value === null) return "missing";
  const hash = createHash("sha256");
  if (typeof value === "string") hash.update(value, "utf8");
  else hash.update(value);
  return `sha256:${hash.digest("hex")}`;
}

function artifactDigest(artifact: GeneratedArtifact): string {
  return contentDigest(artifact.action === "delete" ? null : artifact.content);
}

function encodeBlob(
  content: Exclude<CurrentArtifactContent, null>,
): Uint8Array | string {
  return content;
}

function blobFileName(digest: string): string {
  requireDigest(digest, "blob digest");
  return digest.replace("sha256:", "sha256-");
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function keys(
  value: Record<string, unknown>,
  allowed: readonly string[],
  label: string,
): void {
  for (const key of Object.keys(value)) {
    if (!allowed.includes(key))
      throw new TypeError(`${label} contains unsupported field ${key}`);
  }
}

function requireString(value: unknown, label: string): string {
  if (typeof value !== "string" || value.length === 0)
    throw new TypeError(`${label} must be a non-empty string`);
  return value;
}

function requireNullableString(value: unknown, label: string): string | null {
  if (value === null) return null;
  return requireString(value, label);
}

function requireStateId(value: unknown, label: string): string {
  const text = requireString(value, label);
  if (!STATE_ID_PATTERN.test(text))
    throw new TypeError(`${label} is not a valid state id`);
  return text;
}

function requirePath(value: unknown, label: string): string {
  const text = requireString(value, label);
  if (
    !PORTABLE_PATH_PATTERN.test(text) ||
    path.posix.normalize(text) !== text
  ) {
    throw new TypeError(`${label} must be a portable relative path`);
  }
  return text;
}

function requireDigest(value: unknown, label: string): string {
  const text = requireString(value, label);
  if (text !== "missing" && !DIGEST_PATTERN.test(text))
    throw new TypeError(`${label} must be a sha256 digest or missing`);
  return text;
}

function requireShaDigest(value: unknown, label: string): string {
  const text = requireString(value, label);
  if (!DIGEST_PATTERN.test(text))
    throw new TypeError(`${label} must be a sha256 digest`);
  return text;
}

function requireAction(value: unknown, label: string): "write" | "delete" {
  if (value !== "write" && value !== "delete")
    throw new TypeError(`${label} must be write or delete`);
  return value;
}

function requireManaged(value: unknown, label: string): "managed" {
  if (value !== "managed") throw new TypeError(`${label} must be managed`);
  return "managed";
}

function parseJson(text: string, label: string): unknown {
  try {
    return JSON.parse(text) as unknown;
  } catch (error: unknown) {
    const message = error instanceof Error ? error.message : String(error);
    throw new TypeError(`${label} is not valid JSON: ${message}`);
  }
}

function requireArray(value: unknown, label: string): readonly unknown[] {
  if (!Array.isArray(value)) throw new TypeError(`${label} must be an array`);
  return value;
}

function parseEvidence(
  value: unknown,
  label: string,
): GenerationEvidenceSnapshot {
  if (!isRecord(value)) throw new TypeError(`${label} must be an object`);
  keys(value, ["requestId", "artifactCount", "diagnostics", "evidence"], label);
  const artifactCount = value.artifactCount;
  const diagnostics = value.diagnostics;
  if (
    typeof artifactCount !== "number" ||
    !Number.isInteger(artifactCount) ||
    artifactCount < 0
  ) {
    throw new TypeError(
      `${label}.artifactCount must be a non-negative integer`,
    );
  }
  if (
    typeof diagnostics !== "number" ||
    !Number.isInteger(diagnostics) ||
    diagnostics < 0
  ) {
    throw new TypeError(`${label}.diagnostics must be a non-negative integer`);
  }
  return Object.freeze({
    requestId: requireStateId(value.requestId, `${label}.requestId`),
    artifactCount,
    diagnostics,
    evidence:
      value.evidence === null || value.evidence === undefined
        ? null
        : value.evidence instanceof GenerationEvidence
          ? value.evidence
          : parseGenerationEvidence(value.evidence),
  });
}

function traceShape(trace: TraceReference): TraceReferenceShape {
  return Object.freeze({
    kind: trace.kind,
    id: trace.id,
    reason: trace.reason,
  });
}

function parseTrace(value: unknown, label: string): TraceReferenceShape {
  if (!isRecord(value)) throw new TypeError(`${label} must be an object`);
  keys(value, ["kind", "id", "reason"], label);
  return Object.freeze({
    kind: requireString(value.kind, `${label}.kind`),
    id: requireString(value.id, `${label}.id`),
    reason: requireNullableString(value.reason, `${label}.reason`),
  });
}

function parseReceiptArtifact(
  value: unknown,
  label: string,
): AppliedArtifactReceipt {
  if (!isRecord(value)) throw new TypeError(`${label} must be an object`);
  keys(
    value,
    [
      "id",
      "path",
      "action",
      "ownership",
      "pack",
      "artifact",
      "role",
      "expectedCurrentDigest",
      "appliedDigest",
    ],
    label,
  );
  return Object.freeze({
    id: requireString(value.id, `${label}.id`),
    path: requirePath(value.path, `${label}.path`),
    action: requireAction(value.action, `${label}.action`),
    ownership: requireManaged(value.ownership, `${label}.ownership`),
    pack: requireNullableString(value.pack, `${label}.pack`),
    artifact: requireNullableString(value.artifact, `${label}.artifact`),
    role: requireNullableString(value.role, `${label}.role`),
    expectedCurrentDigest: requireDigest(
      value.expectedCurrentDigest,
      `${label}.expectedCurrentDigest`,
    ),
    appliedDigest: requireDigest(value.appliedDigest, `${label}.appliedDigest`),
  });
}

export function parseLastAppliedReceipt(value: unknown): LastAppliedReceipt {
  if (!isRecord(value))
    throw new TypeError("last-applied receipt must be an object");
  keys(
    value,
    ["version", "runId", "appliedAt", "evidence", "artifacts"],
    "last-applied receipt",
  );
  if (value.version !== GENERATION_STATE_VERSION)
    throw new TypeError(
      `unsupported generation state version ${String(value.version)}`,
    );
  const evidence =
    value.evidence === null
      ? null
      : parseEvidence(value.evidence, "last-applied receipt.evidence");
  return Object.freeze({
    version: GENERATION_STATE_VERSION,
    runId: requireStateId(value.runId, "last-applied receipt.runId"),
    appliedAt: requireString(value.appliedAt, "last-applied receipt.appliedAt"),
    evidence,
    artifacts: Object.freeze(
      requireArray(value.artifacts, "last-applied receipt.artifacts")
        .map((item, index) =>
          parseReceiptArtifact(
            item,
            `last-applied receipt.artifacts[${index}]`,
          ),
        )
        .sort(
          (left, right) =>
            left.path.localeCompare(right.path) ||
            left.id.localeCompare(right.id),
        ),
    ),
  });
}

function parseSavedPlanArtifact(
  value: unknown,
  label: string,
): SavedPlanArtifact {
  if (!isRecord(value)) throw new TypeError(`${label} must be an object`);
  keys(
    value,
    [
      "id",
      "path",
      "action",
      "kind",
      "ownership",
      "pack",
      "artifact",
      "role",
      "expectedCurrentDigest",
      "desiredDigest",
      "blobDigest",
      "trace",
    ],
    label,
  );
  const action = requireAction(value.action, `${label}.action`);
  const kind =
    value.kind === "text" || value.kind === "binary" || value.kind === "delete"
      ? value.kind
      : (() => {
          throw new TypeError(`${label}.kind must be text, binary, or delete`);
        })();
  const blobDigest =
    value.blobDigest === null
      ? null
      : requireShaDigest(value.blobDigest, `${label}.blobDigest`);
  if (action === "write" && blobDigest === null)
    throw new TypeError(`${label}.blobDigest is required for write artifacts`);
  if (action === "delete" && blobDigest !== null)
    throw new TypeError(
      `${label}.blobDigest must be null for delete artifacts`,
    );
  if (action === "delete" && kind !== "delete")
    throw new TypeError(`${label}.kind must be delete for delete artifacts`);
  if (action === "write" && kind === "delete")
    throw new TypeError(`${label}.kind must not be delete for write artifacts`);
  return Object.freeze({
    id: requireString(value.id, `${label}.id`),
    path: requirePath(value.path, `${label}.path`),
    action,
    kind,
    ownership: requireManaged(value.ownership, `${label}.ownership`),
    pack: requireNullableString(value.pack, `${label}.pack`),
    artifact: requireNullableString(value.artifact, `${label}.artifact`),
    role: requireNullableString(value.role, `${label}.role`),
    expectedCurrentDigest: requireDigest(
      value.expectedCurrentDigest,
      `${label}.expectedCurrentDigest`,
    ),
    desiredDigest: requireDigest(value.desiredDigest, `${label}.desiredDigest`),
    blobDigest,
    trace: Object.freeze(
      requireArray(value.trace, `${label}.trace`).map((item, index) =>
        parseTrace(item, `${label}.trace[${index}]`),
      ),
    ),
  });
}

export function parseSavedPlanBundle(value: unknown): SavedPlanBundle {
  if (!isRecord(value)) throw new TypeError("saved plan must be an object");
  keys(
    value,
    ["version", "planId", "createdAt", "evidence", "artifacts"],
    "saved plan",
  );
  if (value.version !== SAVED_PLAN_VERSION)
    throw new TypeError(
      `unsupported saved plan version ${String(value.version)}`,
    );
  return Object.freeze({
    version: SAVED_PLAN_VERSION,
    planId: requireStateId(value.planId, "saved plan.planId"),
    createdAt: requireString(value.createdAt, "saved plan.createdAt"),
    evidence: parseEvidence(value.evidence, "saved plan.evidence"),
    artifacts: Object.freeze(
      requireArray(value.artifacts, "saved plan.artifacts")
        .map((item, index) =>
          parseSavedPlanArtifact(item, `saved plan.artifacts[${index}]`),
        )
        .sort(
          (left, right) =>
            left.path.localeCompare(right.path) ||
            left.id.localeCompare(right.id),
        ),
    ),
  });
}

function parseJournalEntry(value: unknown, label: string): JournalEntry {
  if (!isRecord(value)) throw new TypeError(`${label} must be an object`);
  keys(
    value,
    [
      "id",
      "path",
      "action",
      "previousKind",
      "previousDigest",
      "previousBlobDigest",
    ],
    label,
  );
  const previousKind =
    value.previousKind === "text" ||
    value.previousKind === "binary" ||
    value.previousKind === "missing"
      ? value.previousKind
      : (() => {
          throw new TypeError(
            `${label}.previousKind must be text, binary, or missing`,
          );
        })();
  const previousBlobDigest =
    value.previousBlobDigest === null
      ? null
      : requireShaDigest(
          value.previousBlobDigest,
          `${label}.previousBlobDigest`,
        );
  if (previousKind === "missing" && previousBlobDigest !== null) {
    throw new TypeError(
      `${label}.previousBlobDigest must be null when previousKind is missing`,
    );
  }
  if (previousKind !== "missing" && previousBlobDigest === null) {
    throw new TypeError(
      `${label}.previousBlobDigest is required when previousKind is text or binary`,
    );
  }
  return Object.freeze({
    id: requireString(value.id, `${label}.id`),
    path: requirePath(value.path, `${label}.path`),
    action: requireAction(value.action, `${label}.action`),
    previousKind,
    previousDigest: requireDigest(
      value.previousDigest,
      `${label}.previousDigest`,
    ),
    previousBlobDigest,
  });
}

export function parseApplyJournal(value: unknown): ApplyJournal {
  if (!isRecord(value)) throw new TypeError("apply journal must be an object");
  keys(value, ["version", "runId", "createdAt", "entries"], "apply journal");
  if (value.version !== APPLY_JOURNAL_VERSION)
    throw new TypeError(
      `unsupported apply journal version ${String(value.version)}`,
    );
  return Object.freeze({
    version: APPLY_JOURNAL_VERSION,
    runId: requireStateId(value.runId, "apply journal.runId"),
    createdAt: requireString(value.createdAt, "apply journal.createdAt"),
    entries: Object.freeze(
      requireArray(value.entries, "apply journal.entries")
        .map((item, index) =>
          parseJournalEntry(item, `apply journal.entries[${index}]`),
        )
        .sort(
          (left, right) =>
            left.path.localeCompare(right.path) ||
            left.id.localeCompare(right.id),
        ),
    ),
  });
}

export async function readLastAppliedReceipt(
  root: string,
): Promise<LastAppliedReceipt> {
  let text: string;
  try {
    text = await readFile(
      projectStatePath(root, "state", "last-applied.json"),
      "utf8",
    );
  } catch {
    // Legacy location, before storage moved out of the project.
    text = await readFile(
      path.join(root, ".dryv", "state", "last-applied.json"),
      "utf8",
    );
  }
  return parseLastAppliedReceipt(parseJson(text, "last-applied receipt"));
}

async function writeAtomic(
  filePath: string,
  content: string | Uint8Array,
): Promise<void> {
  await mkdir(path.dirname(filePath), { recursive: true });
  const temporary = path.join(
    path.dirname(filePath),
    `.dryv-write-${path.basename(filePath)}-${process.pid}.tmp`,
  );
  try {
    await writeFile(temporary, content);
    await rename(temporary, filePath);
  } catch (error: unknown) {
    try {
      await unlink(temporary);
    } catch {
      // The temporary may already have been moved or may not exist.
    }
    throw error;
  }
}

async function writeJsonAtomic(
  filePath: string,
  value: unknown,
): Promise<void> {
  await writeAtomic(
    filePath,
    `${JSON.stringify(value, (_key, item: unknown) => (item instanceof GenerationEvidence ? generationEvidencePayload(item) : item), 2)}\n`,
  );
}

async function writeBlob(
  directory: string,
  digest: string,
  content: Exclude<CurrentArtifactContent, null>,
): Promise<void> {
  const filePath = path.join(directory, blobFileName(digest));
  await writeAtomic(filePath, encodeBlob(content));
}

async function readBlob(
  directory: string,
  digest: string,
): Promise<Uint8Array> {
  const content = await readFile(path.join(directory, blobFileName(digest)));
  const actual = contentDigest(content);
  if (actual !== digest)
    throw new TypeError(
      `blob digest mismatch: expected ${digest}, found ${actual}`,
    );
  return content;
}

export async function readSavedPlanBlob(
  root: string,
  planId: string,
  digest: string,
): Promise<Uint8Array> {
  requireStateId(planId, "plan id");
  return readBlob(projectStatePath(root, "plans", planId, "artifacts"), digest);
}

export async function readJournalBlob(
  root: string,
  runId: string,
  digest: string,
): Promise<Uint8Array> {
  requireStateId(runId, "run id");
  return readBlob(
    projectStatePath(root, "journal", runId, "artifacts"),
    digest,
  );
}

export function buildEvidenceSnapshot(
  requestId: string,
  artifacts: readonly GeneratedArtifact[],
  diagnostics: number,
  evidence: GenerationEvidence | null = null,
): GenerationEvidenceSnapshot {
  return Object.freeze({
    requestId: requireStateId(requestId, "request id"),
    artifactCount: artifacts.length,
    diagnostics,
    evidence,
  });
}

export function buildLastAppliedReceipt(
  runId: string,
  applied: readonly ArtifactChange[],
  evidence: GenerationEvidenceSnapshot | null = null,
  appliedAt = new Date().toISOString(),
  previous: LastAppliedReceipt | null = null,
): LastAppliedReceipt {
  const artifacts = new Map(
    (previous?.artifacts ?? []).map((artifact) => [artifact.path, artifact]),
  );
  for (const change of applied) {
    if (change.artifact.ownership !== "managed") continue;
    artifacts.set(change.artifact.path, {
      id: change.artifact.id,
      path: change.artifact.path,
      action: change.artifact.action,
      ownership: "managed",
      pack: change.artifact.pack,
      artifact: change.artifact.artifact,
      role: change.artifact.role,
      expectedCurrentDigest: contentDigest(change.currentContent),
      appliedDigest: artifactDigest(change.artifact),
    });
  }
  return parseLastAppliedReceipt({
    version: GENERATION_STATE_VERSION,
    runId,
    appliedAt,
    evidence,
    artifacts: [...artifacts.values()].sort((left, right) =>
      left.path.localeCompare(right.path),
    ),
  });
}

export function buildSavedPlanBundle(
  planId: string,
  changes: readonly ArtifactChange[],
  evidence: GenerationEvidenceSnapshot,
  createdAt = new Date().toISOString(),
): SavedPlanBundle {
  return parseSavedPlanBundle({
    version: SAVED_PLAN_VERSION,
    planId,
    createdAt,
    evidence,
    artifacts: changes
      .filter((change) => change.artifact.ownership === "managed")
      .filter((change) => change.kind !== "unchanged" && change.kind !== "skip")
      .map((change) => {
        const desiredDigest = artifactDigest(change.artifact);
        return {
          id: change.artifact.id,
          path: change.artifact.path,
          action: change.artifact.action,
          kind: change.artifact.kind,
          ownership: "managed",
          pack: change.artifact.pack,
          artifact: change.artifact.artifact,
          role: change.artifact.role,
          expectedCurrentDigest: contentDigest(change.currentContent),
          desiredDigest,
          blobDigest: change.artifact.content === null ? null : desiredDigest,
          trace: change.artifact.trace.map(traceShape),
        };
      }),
  });
}

export function buildApplyJournal(
  runId: string,
  changes: readonly ArtifactChange[],
  createdAt = new Date().toISOString(),
): ApplyJournal {
  return parseApplyJournal({
    version: APPLY_JOURNAL_VERSION,
    runId,
    createdAt,
    entries: changes
      .filter((change) => change.artifact.ownership === "managed")
      .filter((change) => change.kind !== "unchanged" && change.kind !== "skip")
      .map((change) => {
        const previousDigest = contentDigest(change.currentContent);
        return {
          id: change.artifact.id,
          path: change.artifact.path,
          action: change.artifact.action,
          previousKind:
            change.currentContent === null
              ? "missing"
              : typeof change.currentContent === "string"
                ? "text"
                : "binary",
          previousDigest,
          previousBlobDigest:
            change.currentContent === null ? null : previousDigest,
        };
      }),
  });
}

export async function writeLastAppliedReceipt(
  root: string,
  receipt: LastAppliedReceipt,
): Promise<void> {
  const stateDirectory = projectStatePath(root, "state");
  await touchProjectState(root);
  await mkdir(path.join(stateDirectory, "runs"), { recursive: true });
  await writeJsonAtomic(
    path.join(stateDirectory, "runs", `${receipt.runId}.json`),
    receipt,
  );
  await writeJsonAtomic(
    path.join(stateDirectory, "last-applied.json"),
    receipt,
  );
  await clearPendingApply(root);
  await autoCleanProject(root);
}

export async function writeSavedPlanBundle(
  root: string,
  bundle: SavedPlanBundle,
  changes: readonly ArtifactChange[],
): Promise<void> {
  await touchProjectState(root);
  const planRoot = projectStatePath(root, "plans", bundle.planId);
  const artifactDirectory = path.join(planRoot, "artifacts");
  await mkdir(path.join(planRoot, "artifacts"), { recursive: true });
  for (const change of changes) {
    if (
      change.artifact.ownership !== "managed" ||
      change.artifact.content === null
    )
      continue;
    await writeBlob(
      artifactDirectory,
      artifactDigest(change.artifact),
      change.artifact.content,
    );
  }
  await writeJsonAtomic(path.join(planRoot, "plan.json"), bundle);
  await autoCleanProject(root);
}

export async function readSavedPlanBundle(
  root: string,
  planId: string,
): Promise<SavedPlanBundle> {
  requireStateId(planId, "plan id");
  const text = await readFile(
    projectStatePath(root, "plans", planId, "plan.json"),
    "utf8",
  );
  return parseSavedPlanBundle(parseJson(text, "saved plan"));
}

export async function writeApplyJournal(
  root: string,
  journal: ApplyJournal,
  changes: readonly ArtifactChange[],
): Promise<void> {
  await touchProjectState(root);
  const journalRoot = projectStatePath(root, "journal", journal.runId);
  const artifactDirectory = path.join(journalRoot, "artifacts");
  await mkdir(path.join(journalRoot, "artifacts"), { recursive: true });
  for (const change of changes) {
    if (
      change.artifact.ownership !== "managed" ||
      change.currentContent === null
    )
      continue;
    await writeBlob(
      artifactDirectory,
      contentDigest(change.currentContent),
      change.currentContent,
    );
  }
  await writeJsonAtomic(path.join(journalRoot, "journal.json"), journal);
  await writeJsonAtomic(pendingPath(root), {
    runId: journal.runId,
    journal: contentDigest(JSON.stringify(journal)),
    baseline: await receiptDigest(root),
  });
  await autoCleanProject(root);
}

export async function readApplyJournal(
  root: string,
  runId: string,
): Promise<ApplyJournal> {
  requireStateId(runId, "run id");
  const text = await readFile(
    projectStatePath(root, "journal", runId, "journal.json"),
    "utf8",
  );
  return parseApplyJournal(parseJson(text, "apply journal"));
}

export async function prepareRunLog(
  root: string,
  runId: string,
): Promise<string> {
  requireStateId(runId, "run id");
  await touchProjectState(root);
  const logPath = projectStatePath(root, "logs", `${runId}.log`);
  await mkdir(path.dirname(logPath), { recursive: true });
  await writeAtomic(logPath, "");
  await autoCleanProject(root);
  return logPath;
}

export function assertPlanTargetsDoNotDependOnUnrelatedFiles(
  bundle: SavedPlanBundle,
  unrelatedPath: string,
): boolean {
  requirePath(unrelatedPath, "unrelated path");
  return bundle.artifacts.every((artifact) => artifact.path !== unrelatedPath);
}

export function safeStateTarget(root: string, relative: string): string {
  return resolveSafeProjectPath(root, relative);
}

function pendingPath(root: string): string {
  return projectStatePath(root, "state", "pending-apply.json");
}

async function receiptDigest(root: string): Promise<string> {
  try {
    return contentDigest(JSON.stringify(await readLastAppliedReceipt(root)));
  } catch (error: unknown) {
    if (error instanceof Error && "code" in error && error.code === "ENOENT")
      return "missing";
    throw error;
  }
}

/** Only the newest incomplete apply can be recovered, with its exact prior receipt. */
export async function interruptedApply(root: string): Promise<ApplyJournal> {
  const pending = parseJson(
    await readFile(pendingPath(root), "utf8"),
    "pending apply",
  );
  if (!isRecord(pending)) throw new TypeError("invalid pending apply");
  const journal = await readApplyJournal(
    root,
    requireStateId(pending.runId, "pending run id"),
  );
  if (
    pending.runId !== journal.runId ||
    pending.journal !== contentDigest(JSON.stringify(journal)) ||
    pending.baseline !== (await receiptDigest(root))
  )
    throw new TypeError("pending apply journal or last receipt has changed");
  return journal;
}

export async function clearPendingApply(root: string): Promise<void> {
  try {
    await unlink(pendingPath(root));
  } catch (error: unknown) {
    if (error instanceof Error && "code" in error && error.code === "ENOENT")
      return;
    throw error;
  }
}
