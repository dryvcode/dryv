# How templates receive context

A template receives a typed projection for its planned invocation, not the live Runtime IR graph. The Template Server analyses syntax to report requested paths. The Engine validates that request against the context vocabulary, resolves the semantic subject and projects only the required values. Rendering consumes the supplied template resources and context.

```mermaid
flowchart LR
  accTitle: Requested template context
  accDescr: Template analysis produces requested paths. The Engine validates them and projects canonical IR into context supplied to rendering.
  T[Template source] --> A[Renderer analysis]
  A --> R[Requested paths]
  R --> P[Engine validation and projection]
  I[Canonical IR and plan] --> P
  P --> C[Typed context]
  C --> O[Render output]
```

Read [the context reference](../../reference/context/README.md) for exact available roots and shapes. Selection scope determines the invocation: an `each` enum selection differs from an aggregate selection over operations. Do not copy field access from a different scope and assume the same root exists.

## Choose representations explicitly

Names expose computed variants used by pack output expressions, while literal helpers provide representations appropriate for emitted syntax. A template should not reconstruct semantic relationships or invent a type from a name.

Invariant forms distinguish `kind: any-of-all` from `kind: all-of-any`. Their corresponding flags are `form.is.any_of_all` and `form.is.all_of_any`; only the matching flag is true. Request those exact paths rather than guessing a form from its child expressions. The [projection regression](../../../../source/engine/python/engine/tests/modules/generation/context/test_invariant_form_flags.py) checks both nested forms. An invariant declaration does not imply that every pack supports lowering it.

Authored source origin and template source location are different provenance. Artifact evidence can connect an output to its canonical subject and author origin; render diagnostics identify template failures. Preserve both when diagnosing a wrong enum or invalid render rather than inventing a fallback value.

Jinja, Handlebars and Liquid support analysed generation in the maintained examples. Mustache remains render-only and cannot substitute for an analysed provider. Unknown paths and unsupported constructs should produce explicit diagnostics, not silently empty context.

For a concrete path from selection through output, follow [the first pack walkthrough](../../tutorials/first-pack.md). To verify a context change, run the owning Engine projection tests, renderer analysis tests and affected pack fixture; changing prose alone cannot establish that a field exists.

## Minimal Engine fixture template

This complete template is compared with its maintained source by the docs check. Owning pack/renderer tests prove behavior; text equality alone does not.

<!-- docs:snippet minimal-schema-template -->

```jinja
Schema {{ schema.name.pascal }} in group {{ schema.group.name.raw }}
```
