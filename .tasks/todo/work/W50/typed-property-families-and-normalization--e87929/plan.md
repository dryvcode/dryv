---
{id: GRP-A8C873E87929,name: Typed property families and normalization,type: documentation,extra: {created_at: 2026-12-09T03:08:02.521Z}}
---

# Implementation plan

Start with focused regression tests for immutable derivation, constraint clearing and decorator identity. Extend typed authoring builders and family registration together so class identity and member types remain available to standard Python checkers. Emit complete ordinary property declarations with dotted member identities, and keep field optionality and nullability separate. Add optional trimming metadata to the existing v1alpha1 string contracts, snapshot contracts and pack-facing contexts without widening snapshot type resolution. Validate the full path through the real project interpreter and compiler. Add readable examples and documentation describing Unicode whitespace semantics and pack responsibilities. Finally run affected package tests, Python typechecks, import checks, documentation validation and the repository check, recording unrelated failures separately. No runtime validators or active Sourceit contract changes are included.
