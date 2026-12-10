# Pack composition follow-up

Status: proposed investigation. Owner: Engine planning and Client resource resolution.

Reusable sources, application activations, inject/unit layouts, typed actions, lock contracts and stale reporting already have implementation. The [historical pack redesign](../archive/pack-redesign/README.md) is evidence of discussion, not the current specification.

Before changing behavior, reproduce a concrete lifecycle gap with the current Backend/Web packs or a bounded fixture. Compare current locking, dependency resolution and stale-file behavior with the owning tests. Do not call a whole feature missing because an old review says it was partial.

Acceptance requires a reviewed problem statement, exact affected contracts, useful negative/positive tests, deterministic planning/rendering, and updated [pack](../../documentation/reference/packs/manifest.md) and [Usage](../../documentation/reference/configuration/usage.md) references. Keep `v1alpha1`; do not add aliases or a replacement contract family.
