# Python authoring and compilation: current acceptance

> Historical evidence. This page preserves its original investigation/proposal state; commands, paths and capability claims below are not the current product specification. Use the [current documentation](../../README.md) before implementing or running anything.

Verified on **2026-12-09**, on `develop`.

## Result for the current goal

The public authoring pass and actual subprocess compilation pass are complete for the retained
supported Python/TypeScript baseline. The [finite checklist](../../../source/plugins/authoring/python/compiler/tests/consumers/authoring_checklist.json) maps every
retained entrypoint to a public behavior example and records authoring and compilation separately.
All twelve sections have passing results; no supported row remains failing or unchecked.

This is authoring and compiler acceptance. Runtime IR semantic correctness, independent SDK
parity, Engine/backend enforcement, installed artifacts and generated applications remain the
explicit follow-up agreed for this goal. Historical broader verification reports and original
SDK obligations remain in Git and in the unchanged baseline/catalog files; old coarse counts
are not the current completion criteria.

## Evidence

- [Compilation report](../../../source/plugins/authoring/python/compiler/tests/consumers/compilation_results.json): 47 example roots pass actual project-interpreter
  execution, authored capture, snapshot decoding, reference resolution, compiler lowering and
  JSON serialization. Each result includes the entrypoint and output checksum.
- [Verification driver](../../../source/plugins/authoring/python/compiler/tests/consumers/verify_compilation.py): uses the author package's virtualenv for project
  execution and `compile_document` in the compiler environment. It does not call Engine validation.
  A source digest and coverage regression reject stale or missing evidence.
- The retained [entrypoint baseline](../../../source/plugins/authoring/python/compiler/tests/consumers/official_entrypoints_baseline.json) is fully mapped. Aliases,
  state contracts, references and registration helpers share their owning behavior evidence;
  they do not require a legacy public API or count as extra semantic features.
- Positive consumers and individually marked invalid cases are checked with standard mypy and
  Pyright. The SDK remains dependency-free and uses existing `v1alpha1` contracts.
- Author/compiler package tests, Python typechecks, import checks, Ruff and documentation checks
  accompany the final proof run. Exact final counts are recorded in the task's completion evidence.

## Examples to review

| Area                                | Public consumer                                                                                                                                                                                                                                                                                                                                                           |
| ----------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Collaboration                       | [Application entrypoint](../../../source/plugins/authoring/python/compiler/tests/consumers/author.py), [schemas](../../../source/plugins/authoring/python/compiler/tests/consumers/collaboration/models.py), [behavior](../../../source/plugins/authoring/python/compiler/tests/consumers/collaboration/behavior.py)                                                      |
| Coordinated applications            | [Coordinated project](../../../source/plugins/authoring/python/compiler/tests/consumers/coordinated/author.py)                                                                                                                                                                                                                                                            |
| Catalog                             | [Production public catalog fixture](../../../source/plugins/authoring/python/compiler/tests/fixtures/catalog_app.py)                                                                                                                                                                                                                                                      |
| Properties and structured types     | [Property matrix](../../../source/plugins/authoring/python/compiler/tests/consumers/capability_examples/propertymatrix.py), [pure type nodes](../../../source/plugins/authoring/python/compiler/tests/consumers/capability_examples/typeprimitives.py)                                                                                                                    |
| Fields, inheritance and projections | [Field contracts](../../../source/plugins/authoring/python/compiler/tests/consumers/capability_examples/fieldcontracts.py), [schema contracts](../../../source/plugins/authoring/python/compiler/tests/consumers/capability_examples/schemacontracts.py)                                                                                                                  |
| Storage                             | [Storage variants](../../../source/plugins/authoring/python/compiler/tests/consumers/capability_examples/storagevariants.py), [views/index options](../../../source/plugins/authoring/python/compiler/tests/consumers/capability_examples/storagecontracts.py)                                                                                                            |
| Expressions and policies            | [Expression matrix](../../../source/plugins/authoring/python/compiler/tests/consumers/capability_examples/expressionmatrix.py), [typed rule equivalents](../../../source/plugins/authoring/python/compiler/tests/consumers/capability_examples/ruleequivalents.py)                                                                                                        |
| Operations and persistence          | [Operation matrix](../../../source/plugins/authoring/python/compiler/tests/consumers/capability_examples/operationmatrix.py), [mutation matrix](../../../source/plugins/authoring/python/compiler/tests/consumers/capability_examples/mutationmatrix.py), [queries](../../../source/plugins/authoring/python/compiler/tests/consumers/capability_examples/querymatrix.py) |
| Transactions and composition        | [Transaction matrix](../../../source/plugins/authoring/python/compiler/tests/consumers/capability_examples/transactionmatrix.py), [composition matrix](../../../source/plugins/authoring/python/compiler/tests/consumers/capability_examples/compositionmatrix.py)                                                                                                        |
| Relationships                       | [Cardinality/lifecycle choices](../../../source/plugins/authoring/python/compiler/tests/consumers/capability_examples/relationmatrix.py)                                                                                                                                                                                                                                  |
| Events and workflows                | [Workflow matrix](../../../source/plugins/authoring/python/compiler/tests/consumers/capability_examples/workflowmatrix.py), [approval](../../../source/plugins/authoring/python/compiler/tests/consumers/capability_examples/approval.py), [parallel joins](../../../source/plugins/authoring/python/compiler/tests/consumers/capability_examples/joins.py)               |
| Interfaces and interaction          | [Interface matrix](../../../source/plugins/authoring/python/compiler/tests/consumers/capability_examples/interfacematrix.py), [interaction/theme matrix](../../../source/plugins/authoring/python/compiler/tests/consumers/capability_examples/interactionmatrix.py)                                                                                                      |

## Scoped authentication addition

The [focused example](../../../source/plugins/authoring/python/compiler/tests/consumers/capability_examples/authentication.py) uses an explicit app requirement,
a public group default and operation exceptions. Requirements resolve during fresh capture:
operation → nearest explicit group/parent → composing app → `False`. Shared-operation conflicts
require an explicit group or operation choice. No policy, access grant, transport or implementation
is introduced. All 45 prior compilation digests remain unchanged; the new example is root 46.
Author tests cover precedence, strict booleans, ownership and snapshot isolation; a compiler
subprocess test compares the result with independent explicit operation requirements. A local
SourceIt trial reduced 39 repeated requirements to one app default plus a public registration
exception, matched its retained TypeScript canonical baseline and generated zero differing files.
SourceIt deployment remains dependent on an updated, committed SDK revision; no vendor source
or dependency pin is silently patched.

## Property families addition

The [property family consumer](../../../source/plugins/authoring/python/compiler/tests/consumers/capability_examples/propertyfamilies.py) uses `base` and typed,
immutable `derive()` builders. It adds root 47; every previously recorded example digest remains
unchanged. Derived contracts emit ordinary complete properties with explicit group ownership,
including dotted identities such as `shared.Name.allowEmpty`. Optionality and nullability
remain field usage. Both checkers cover value types and distinct string/numeric/temporal/enum
builder methods; registration rejects inheritance, descriptor reuse and collisions.

The feature's compiler regressions execute actual subprocess capture, compare independently
authored complete declarations by semantic digest, validate the full example with the Engine,
and check failed-capture recovery and source origins. Engine tests expose explicit trimming
metadata through bounded pack contexts and reject invalid normalization shapes. No application
validators or packs were rewritten; metadata does not imply runtime enforcement. Sourceit's
active contracts remain unchanged. These focused semantic checks do not claim completion of
the broader baseline audit described above.

## Genuine existing restrictions

The checklist retains the exact reproducer, diagnostic, contract boundary and separately
reviewable proposal for each restriction:

- Direct mutation input references select one top-level field. Nested transaction values are
  supported; deeper direct mutation assignment selectors have no existing path contract.
- Transaction roots require schema/projection input and output contracts. Operations called
  inside transactions can have absent, scalar, schema or array ports.
- Execution paths traverse named schemas/composites and guaranteed array indices. Dynamic
  record keys and tuple positions do not acquire named-object path guarantees.
- View context sources are whole named values. Nested collect targets are supported, but
  `ViewContextRefState` has no context-source subfield path.
- Value usage defaults cannot occupy pure type-expression positions. Schema field defaults
  and explicit omission in object type declarations remain supported.

The collaboration example also continues to state that dependency-graph acyclicity is not an
Engine-enforced guarantee. Policies, workflow declarations and custom operations remain contracts;
they do not implement authorization, event delivery, persistence or executable handlers.

## Changes made during final reconciliation

The final review exposed and fixed missing pure primitive type constructors, incomplete relation
cardinality typing, interaction metadata and nested part selections/context targets. HTTP scope
facets preserve storage defaults without supplying access or implementations. Typed assignment
regressions cover nullable values and target-specific defaults.

Compiler discovery now preserves virtualenv executable paths rather than resolving their symlinks
to a shared base interpreter. Distinct environments do not inherit the compiler's source path.
Regressions reproduced both defects before the fix, and all example compilations were rerun after it.

## Next task

Review the emitted IR against independent equivalent declarations, run Engine acceptance and
backend planning checks, investigate cross-consumer default/null and path behavior, then verify
installed artifacts and generated applications. These checks should report their own concrete
results and restrictions; they do not reopen this completed authoring/compilation checklist.
