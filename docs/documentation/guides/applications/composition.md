# Generate coordinated applications

[Store](../../../../examples/store/README.md) provides two canonical applications from one Python project: `shop` and `office`. Read [its entrypoint](../../../../examples/store/contracts/author.py) alongside [its usage configuration](../../../../examples/store/dryv.yaml).

Both applications compose shared groups and the same logical store. Each explicitly provides its own operations. Sharing declarations does not grant another application's operation participation or database access.

The `shop` activation in the real configuration is:

```yaml
applications:
  shop:
    authoring: { $ref: "#/sources/authoring/main" }
    application: { $ref: "#/applications/shop" }
    packs: [{ $ref: "#/packs/shop-api" }, { $ref: "#/packs/shop-web" }]
```

This is an excerpt; the complete configuration defines the source, both applications, pack activations and destinations. `shop` output goes to `_generated/shop` and `_generated/web/shop`; `office` goes to its corresponding folders. Both include shared models and SQL because their groups are shared, while routes and client operations follow their provided operations.

```bash
bun run example:store
bun run example store test
```

Stop the running app with Ctrl+C before running the test command. One handwritten FastAPI process mounts both route sets, and one SQLite file serves both applications. This example does not demonstrate distributed deployment or transactions across databases.

The generated authorization hook passes requirements to handwritten `app/auth.py`; it does not evaluate Policy rules. The declared transaction, workflow, events and schedule do not create an executor. Store's services implement the order transaction themselves. Preserve this distinction when extending the contract or documentation.

See [usage reference](../../reference/configuration/usage.md) for configuration ownership and [running examples](running-examples.md) for generated files and reset effects.
