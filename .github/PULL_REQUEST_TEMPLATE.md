## What and why

<!-- What does this change do, and why? Link the issue it closes: "Closes #123". -->

## How it was checked

<!-- The commands you ran and their result, for example `bun run check`, or the package tests you ran. -->

## Checklist

- [ ] The change is focused, and unrelated cleanups are in a separate pull request.
- [ ] `bun run check` passes (or I listed which checks I ran and why the others do not apply).
- [ ] Tests are added or updated, and docs are updated where behaviour changed (`bun run check:docs` passes).
- [ ] No parent-relative imports, no `dict[str, Any]` / `Record<string, unknown>` past the parsing boundary, and no new `v1alpha2`/`v2` contracts.
- [ ] Nothing here calls, requires or assumes the Dryv Platform or its published CLI. Checks may use the included starter CLI in `source/cli`; any external CLI override is noted below.
- [ ] Every commit is signed off (`git commit -s`), certifying the [Developer Certificate of Origin](DCO).
- [ ] New dependencies are under a permissive license (Apache-2.0, MIT, BSD, ISC), and the lockfiles are updated. I kept `LICENSE` and `NOTICE` intact.
- [ ] No secrets, internal hostnames or private email addresses are included.

## Notes for the reviewer

<!-- Anything that needs a CLI to verify (and whether you ran it), breaking changes, follow-ups. -->
