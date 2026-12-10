# Dryv documentation

Start with a working application, then follow the pipeline to exact contracts. These sources describe the open-source repository; published Platform products have separate documentation.

## Learn and use

[Published documentation](documentation/README.md) contains the verified product pages. The other top-level folders are repository guidance and design records, not website content.

- [First generation](documentation/tutorials/first-generation.md): run Todo, regenerate and inspect provenance.
- [First pack](documentation/tutorials/first-pack.md): selections, planned names, templates and verified output.
- [Task guides](documentation/guides/README.md): authoring, examples, composition, checks and troubleshooting.
- [Concepts](documentation/concepts/README.md): architecture, system ownership and the generation workflow.
- [Reference](documentation/reference/README.md): current IR, Usage, packs, context and protocols.

## Contribute and design

- [Contributor guide](contributing/README.md): shared coding, testing, approval and documentation rules.
- [Design](design/README.md): vision, accepted decisions, proposals and historical investigations.
- [Changelog](CHANGELOG.md): releases owned by this repository.

`manifest.yaml` catalogs official pages, important source/test relationships and managed snippets. Public entries are an explicit website allowlist; contributor rules, design history, fixtures and ignored local work are excluded. On-disk moves preserve document identity and public routes.

Run `bun run check:docs` for tracked Markdown, links/anchors, catalog integrity and managed snippets. Owning tests and `bun run check:examples` prove behavior; the docs check alone does not.
