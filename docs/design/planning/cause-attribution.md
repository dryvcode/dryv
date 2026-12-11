# Finer cause attribution

Status: proposal; implementation scope requires approval. Current tracing, artifact explanations, cross-run analysis and explicit checkpoints remain implemented and must be preserved.

Potential follow-up work includes finer fingerprints where a combined digest cannot isolate a cause, a persisted evaluated `ChangePlan`, and semantic inspection such as `explain ir`. Any persisted plan must derive from the existing deterministic GenerationPlan and generation evidence rather than replacing planning or introducing another semantic authority.

A separate Client implementation or language-aware analysis would be needed to attribute effects inside handwritten source. Do not claim exact downstream impact from generated text alone. Approval and tests must define the evidence boundary before adding such a claim.

Read [current cause and effect](../../documentation/concepts/generation/cause-and-effect.md) before changing the model. This page records unresolved direction; it is not a supported command reference or an approved implementation schedule.
