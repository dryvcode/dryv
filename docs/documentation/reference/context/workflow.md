# workflow

## Intent

A named orchestration graph connecting operation/workflow calls, event waits, data bindings, policies, transitions, and outputs.

Exact selection subject:

```yaml
subject: workflow
```

Canonical Runtime IR is the semantic authority. This page documents its renderer-facing projection.

## Scope envelope

| Scope                 | Context                              |
| --------------------- | ------------------------------------ |
| `each`                | `workflow: WorkflowContext`          |
| `all`                 | `workflows: WorkflowContext[]`       |
| collection candidates | `collects.group`, `collects.feature` |

For `collects.<dimension>`, the singular collector is added beside the plural selected-subject array. A collector is valid only when ownership is semantically provable.

## Context tree

| Context path                       | Type                                       | Meaning / template use                                               |
| ---------------------------------- | ------------------------------------------ | -------------------------------------------------------------------- |
| `workflow.id`                      | `string`                                   | Opaque stable semantic identity.                                     |
| `workflow.name`                    | `NameContext`                              | Stable semantic identity and finite naming variants.                 |
| `workflow.description`             | `string\|null`                             | Human semantic description.                                          |
| `workflow.tags`                    | `string[]`                                 | Semantic classifiers; empty when none.                               |
| `workflow.roles`                   | `string[]`                                 | Descriptive role words from this concept's own set; empty when none. |
| `workflow.notes`                   | `NoteContext[]`                            | Advisory usage/security/implementation notes.                        |
| `workflow.group`                   | `SemanticLinkContext\|null`                | Owning semantic group.                                               |
| `workflow.feature`                 | `SemanticLinkContext\|null`                | Canonical owning feature.                                            |     |
| `workflow.role`                    | `saga\|process\|approval\|scheduled\|null` | Semantic workflow role.                                              |
| `workflow.inputs`                  | `ValuePortContext[]`                       | Named ordered inputs; each port.value uses SemanticValueContext.     |     |
| `workflow.outputs`                 | `ValuePortContext[]`                       | Named ordered outputs; each port.value uses SemanticValueContext.    |     |
| `workflow.start`                   | `WorkflowStepLinkContext`                  | Starting step.                                                       |
| `workflow.steps`                   | `WorkflowStepContext[]`                    | Named deterministic steps.                                           |
| `workflow.steps[].name`            | `NameContext`                              | Step identity.                                                       |
| `workflow.steps[].kind`            | `operation\|workflow\|wait\|fork\|join`    | Structural variant.                                                  |
| `workflow.steps[].operation`       | `SemanticLinkContext\|null`                | Operation target.                                                    |
| `workflow.steps[].workflow`        | `SemanticLinkContext\|null`                | Nested workflow target.                                              |
| `workflow.steps[].event`           | `SemanticLinkContext\|null`                | Waited event.                                                        |
| `workflow.steps[].timeout.seconds` | `integer\|null`                            | Wait timeout.                                                        |
| `workflow.steps[].inputs`          | `StepInputBindingContext[]`                | Target input ← workflow/step/event source.                           |
| `workflow.transitions`             | `WorkflowTransitionContext[]`              | From/to step links plus optional policy.                             |
| `workflow.output_bindings`         | `WorkflowOutputBindingContext[]`           | Workflow output ← semantic source.                                   |

## Usage rules

- Step maps become arrays with explicit names.
- All source/target refs resolve to bounded port/step/link objects.
- Workflow ports expose `NameContext`; unnamed ports receive deterministic fallback names.
- `fork` and `join` nodes have no operation, workflow or event target. Their pairing, join mode and branch bindings are canonical workflow facts, but the current `WorkflowStepContext` does not project those details. See [workflow IR](../ir/workflows.md).

## Template example — Jinja / orchestration skeleton

```jinja
async def {{ file.symbol }}({% for p in workflow.inputs %}{{ p.name.snake }}{% if not loop.last %}, {% endif %}{% endfor %}):
{% for step in workflow.steps %}
    # {{ step.name.local }} — {{ step.kind }}
{% if step.kind == "operation" %}
    await {{ step.operation.name.snake }}(...)
{% endif %}
{% endfor %}
```

The example uses semantic context only. Any `renderType`/`render_type` helper shown is a pack-owned macro/partial consuming the documented `TypeContext`, not hidden Dryv context.
