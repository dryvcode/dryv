# Documentation maintenance

Documentation is reviewed with code. A current capability needs implementation and meaningful evidence; a future idea belongs in design planning. Do not erase evidence to hide a regression.

## Review changes

Changes to behavior, contracts, diagnostics, configuration, generated output, dependencies or supported tool versions require reviewing relevant docs, examples and verification commands. Update them in the same approved change. For internal refactors with no reader-visible effect, explain why no prose change is needed.

Before each batch compare HEAD and working-tree changes against the review baseline. Preserve user edits and check affected code again. The catalog's `tracks` patterns identify potentially affected pages; they do not prove semantic coverage or require cosmetic edits.

A reference states current shapes, rules, ownership, availability, a valid example and useful failure cases. A tutorial states its outcome, prerequisites, inputs, commands, expected results and cleanup. Label partial examples and intentional failures. Distinguish generated, handwritten and declaration-only behavior.

## One source of truth

Use `docs/manifest.yaml` for stable IDs, paths, audience, state, approved public routes, important source/test links, verification commands and snippet bindings. Never use it as an approval registry. Preserve IDs across moves; record approved retirements explicitly with a reason and replacement where relevant.

Keep runnable sources in their owning examples or fixtures, not a duplicate docs implementation. A managed fenced block follows `<!-- docs:snippet ID -->`; the catalog maps it to a whole source file. The checker compares text, while owning tests prove behavior. Never run arbitrary shell fences.

Keep README files beside components as purpose/install/run/check/limits entrypoints. Detailed architecture, API and operational guidance belongs here. Root/GitHub entrypoints, scoped AGENTS files and a `CHANGELOG.md` beside a pack manifest are deliberate exceptions. Task records, prototypes and handoffs in ignored `.docs/` never supply required docs or test inputs.

## Public documentation boundary

Only current public product pages are eligible for the website. Contributor rules, decisions, proposals, archives, fixtures, `.docs/`, generated output and application databases are excluded. Public links to code/evidence resolve to the pinned source commit during future website import.

The independent [publication workflow](../../../.github/workflows/docs-publish.yml) requests import of the triggering main revision. Configure the protected `docs-publication` environment with the HTTPS endpoint variable `DRYVCODE_DOCS_PUBLISH_URL` and the scoped secret `DRYVCODE_DOCS_PUBLISH_KEY`. Restrict the environment to main. The workflow has no checkout, pull request trigger or repository permissions. A manual dispatch on main retries that revision. Platform validates the complete allowlist and proposed removals, stores artifacts and activates one complete current snapshot. Keep history for release evidence and rollback. Retired pages leave pages/navigation/search/raw Markdown/AI exports and cannot reappear through fallback copies. Publishing failures fail that independent job; Engine workflows do not call it. Keep the importer, credentials, database and site implementation outside this repository.

## Verify and review

Run `bun run check:docs`, formatting, owning tests and affected example checks. Review changed assertions and removed pages explicitly. Record failed, skipped and external proofs accurately. Never promise the docs checker establishes correctness or user approval.

## Organize by subject

Keep the three root groups: public `documentation/`, shared `contributing/`, and repository-only `design/`. Inside product docs, separate tutorials, task guides, notes and exact reference; group related pages by subject rather than flattening those folders. Use a short README for reading order and links, not a duplicate specification. Avoid deep chains or filler pages merely to populate a group.

Use descriptive filenames for current documentation. Navigation order belongs in indexes and the manifest, not `00-`/`01-` filename prefixes. Preserve existing numbered decisions and historical series. A source move preserves document IDs and public routes; new paths do not rename semantic subjects or package namespaces.
