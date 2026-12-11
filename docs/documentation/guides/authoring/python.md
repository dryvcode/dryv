# Author meaning in Python

Start with [Store's entrypoint](../../../../examples/store/contracts/author.py), then follow its catalog, customer and order modules. Run `bun run setup` from the checkout before generating.

The package imports through the native `dryv.author` namespace:

```python
from dryv.author import dryv
```

The entrypoint assembles registered declarations into explicit applications and exports a project:

```python
project = dryv.Project("store").stores(Databases).apps(shop, office)
```

This excerpt depends on the store and application declarations above it. Read the complete entrypoint rather than treating it as a standalone example. `dryv.yaml` selects the Python entrypoint and activates backend/web output for each application.

The compiler captures authored state in the project's interpreter, resolves identities and streams canonical records for Runtime acceptance. The Author SDK does not select packs or output paths. Use `author.py` for an entrypoint; a local `dryv.py` can shadow the namespace.

## Generate and verify

```bash
bun run example store generate
bun run example store test
bun run example store check
```

These commands install dependencies, generate output with actions and check the example. The full `bun run check:examples` verifies strict typing and deterministic clean generation too. Component development uses `bun run source author python test` and `bun run source compiler python test`.

Store demonstrates projections, shared values, relations and operation participation. Queries, authorization and transactions still need the handwritten implementation; workflows, emitted events and schedules remain declarations only in these packs. Preserve [the explicit capability matrix](../../../../examples/store/README.md#what-the-contract-covers-and-what-actually-runs).

Follow [the example rules](../../../../examples/AGENTS.md) and use same-directory or namespace imports, never parent-relative imports. For the SDK surface and genuine restrictions, read [the Python Author README](../../../../source/plugins/authoring/python/author/README.md). Report unsupported behavior before changing contracts, evidence or component code outside the approved example scope.
