# Pack contract overview

The implemented [pack manifest reference](manifest.md) describes selections, templates, inputs, generated dependencies, ownership and composition slots. Pack layout is `inject` or `unit`; `package` is optional metadata whose name references a declared pack input. Renderer requirements use `plugins`.

Scaffold resources use `.sf` immediately before the renderer suffix, for example `settings.json.sf.j2`. Clients preserve an existing scaffold; managed output follows normal conflict handling.

Usage selects sources, destinations, pack activations and reusable actions. [Generation actions](../configuration/actions.md) are typed Engine data executed by clients. The existing `dryv.lock.yaml` schema records resolution and environment evidence; a lock does not replace native dependency locks or generation checkpoints. See the [schema reference](../../../../source/schemas/README.md).

The [historical redesign record](../../../design/archive/pack-redesign/README.md) preserves its decisions and proposed examples. Its implementation checklists do not establish current support; use the current manifest, usage contracts and their tests.

Canonical Runtime IR remains the semantic authority. Existing contracts evolve in `v1alpha1`.
