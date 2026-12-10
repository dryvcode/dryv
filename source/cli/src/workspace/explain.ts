import type {
  ChangeAnalysis,
  ChangeCause,
  GeneratedEffect,
  GenerationEvidence,
} from "#root/src/contracts/api.js";
import type { PlannedArtifact } from "#root/src/contracts/foundation.js";
import type { DriftFact } from "./drift.ts";

export interface ArtifactExplanation {
  readonly path: string;
  readonly artifactId: string;
  readonly ownership: "managed" | "scaffold";
  readonly pack: string | null;
  readonly packKey: string | null;
  readonly template: string | null;
  readonly selection: string | null;
  readonly subjects: readonly string[];
  readonly symbols: readonly string[];
  readonly dependencies: readonly string[];
  readonly exports: readonly string[];
  readonly drift: DriftFact;
  readonly conflict: boolean;
  readonly causes: readonly ChangeCause[];
  readonly effects: readonly GeneratedEffect[];
  readonly generatedDependents: readonly GeneratedEffect[];
  readonly authoringProvenance: readonly string[];
  readonly projectImpact: "not analysed";
}

export interface ChangeExplanation {
  readonly version: "dryv.explain-change/v1alpha1";
  readonly analysisAvailable: boolean;
  readonly causes: readonly ChangeCause[];
  readonly effects: readonly GeneratedEffect[];
  readonly counts: {
    readonly artifactsChanged: number;
    readonly symbolsChanged: number;
    readonly dependenciesChanged: number;
    readonly exportsChanged: number;
    readonly generatedDependentsAffected: number;
  };
  readonly projectImpact: "not analysed";
}

function artifactByPath(
  evidence: GenerationEvidence | null,
  path: string,
): PlannedArtifact | null {
  return evidence?.artifacts.find((artifact) => artifact.path === path) ?? null;
}

function artifactTrace(
  evidence: GenerationEvidence | null,
  artifactId: string,
) {
  return (
    evidence?.trace.artifacts.find(
      (artifact) => artifact.artifact === artifactId,
    ) ?? null
  );
}

function subjectKey(subject: {
  readonly subject: string;
  readonly ref: string;
  readonly part: string | null;
}): string {
  return subject.part === null
    ? `${subject.subject} ${subject.ref}`
    : `${subject.subject} ${subject.ref}.${subject.part}`;
}

function authoringForArtifact(
  evidence: GenerationEvidence | null,
  artifact: PlannedArtifact | null,
): readonly string[] {
  if (evidence === null || artifact === null) return [];
  const refs = new Set(artifact.subjects.map((subject) => subject.ref));
  const trace = artifactTrace(evidence, artifact.id);
  for (const item of trace?.context ?? []) {
    for (const ref of item.semanticRefs) refs.add(ref);
  }
  return Object.freeze(
    evidence.trace.authoringProvenance
      .filter((item) => refs.has(item.ref))
      .map((item) => {
        if (!item.available || item.location === null)
          return `${item.ref}: unavailable`;
        const location = [
          item.location.path,
          item.location.line,
          item.location.line === null ? null : item.location.column,
        ]
          .filter((part) => part !== null)
          .join(":");
        return `${item.ref}: ${location}`;
      })
      .sort(),
  );
}

function effectsForArtifact(
  analysis: ChangeAnalysis | null,
  artifactId: string,
): readonly GeneratedEffect[] {
  return Object.freeze(
    (analysis?.effects ?? []).filter(
      (effect) => effect.artifact === artifactId,
    ),
  );
}

function causesForEffects(
  analysis: ChangeAnalysis | null,
  effects: readonly GeneratedEffect[],
): readonly ChangeCause[] {
  if (analysis === null) return [];
  const ids = new Set(effects.flatMap((effect) => effect.causes));
  return Object.freeze(analysis.causes.filter((cause) => ids.has(cause.id)));
}

export function explainArtifact(
  fact: DriftFact,
  evidence: GenerationEvidence | null,
  analysis: ChangeAnalysis | null = null,
): ArtifactExplanation {
  const artifact = artifactByPath(evidence, fact.path);
  const effects = effectsForArtifact(analysis, artifact?.id ?? fact.artifact);
  return Object.freeze({
    path: fact.path,
    artifactId: artifact?.id ?? fact.artifact,
    ownership: fact.ownership,
    pack: artifact?.pack ?? null,
    packKey: artifact?.packKey ?? null,
    template: artifact?.template ?? null,
    selection: artifact?.trace.selection ?? null,
    subjects: Object.freeze((artifact?.subjects ?? []).map(subjectKey).sort()),
    symbols: Object.freeze(
      (artifact?.symbols ?? []).map((symbol) => symbol.value).sort(),
    ),
    dependencies: Object.freeze(
      (artifact?.dependencies ?? [])
        .map((dependency) => dependency.path)
        .sort(),
    ),
    exports: Object.freeze(
      (artifact?.exports ?? []).map((member) => member.path).sort(),
    ),
    drift: fact,
    conflict:
      fact.ownership === "managed" &&
      fact.classification === "manual-drift-and-generation-change",
    causes: causesForEffects(analysis, effects),
    effects,
    generatedDependents: Object.freeze(
      effects.filter(
        (effect) => effect.kind === "generated-dependent-affected",
      ),
    ),
    authoringProvenance: authoringForArtifact(evidence, artifact),
    projectImpact: "not analysed",
  });
}

export function explainChange(
  analysis: ChangeAnalysis | null,
): ChangeExplanation {
  const effects = analysis?.effects ?? [];
  return Object.freeze({
    version: "dryv.explain-change/v1alpha1",
    analysisAvailable: analysis !== null,
    causes: Object.freeze([...(analysis?.causes ?? [])]),
    effects: Object.freeze([...effects]),
    counts: Object.freeze({
      artifactsChanged: effects.filter(
        (effect) =>
          effect.kind === "artifact-introduced" ||
          effect.kind === "artifact-removed" ||
          effect.kind === "artifact-changed" ||
          effect.kind === "path-changed",
      ).length,
      symbolsChanged: effects.filter(
        (effect) => effect.kind === "symbol-changed",
      ).length,
      dependenciesChanged: effects.filter(
        (effect) => effect.kind === "generated-dependency-changed",
      ).length,
      exportsChanged: effects.filter(
        (effect) => effect.kind === "export-changed",
      ).length,
      generatedDependentsAffected: effects.filter(
        (effect) => effect.kind === "generated-dependent-affected",
      ).length,
    }),
    projectImpact: "not analysed",
  });
}
