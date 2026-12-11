# Context design questions

These questions and suggestions were moved from the context reference. They are unverified design notes, not supported capabilities or implementation commitments. Some suggestions predate current contracts and may already be implemented. Check the linked reference, typed models and tests before proposing work; retain only gaps demonstrated by a real pack. Canonical Runtime IR remains the sole semantic authority.

## [README](../../documentation/reference/context/README.md)

### Audit standard

For every subject file ask:

1. Can a real pack generate useful code without parsing raw refs or map keys?
2. Is the context renderer-neutral?
3. Are relationships resolved but bounded?
4. Are target-language details kept out of semantic context?
5. Does the example prove the context is actually usable?
6. What Runtime IR changes does this imply?
7. Does any nested unit independently cause artifacts and deserve a subject?

## [event](../../documentation/reference/context/event.md)

### Runtime IR implications to audit

- Current event model is broadly useful; reverse emitter links can be derived if packs prove the need.

### Audit questions

- Can a real event pack generate code without parsing raw IR storage conventions?
- Is any field here present only because the current IR happens to store it?
- Does any nested item need first-class selection of its own?

## [expression](../../documentation/reference/context/expression.md)

### Runtime IR implications to audit

- Reusable expressions should gain consistent metadata/group ownership.
- Provide a normalized inspectable node discriminator.

### Audit questions

- Can a real expression pack generate code without parsing raw IR storage conventions?
- Is any field here present only because the current IR happens to store it?
- Does any nested item need first-class selection of its own?

## [failure](../../documentation/reference/context/failure.md)

### Runtime IR implications to audit

- Current `Failure` should inherit universal semantic metadata because the pack contract permits tag filtering.

### Audit questions

- Can a real failure pack generate code without parsing raw IR storage conventions?
- Is any field here present only because the current IR happens to store it?
- Does any nested item need first-class selection of its own?

## [operation](../../documentation/reference/context/operation.md)

### Runtime IR implications to audit

Effective path resolution is derived from existing canonical scope facts; it does not add Runtime IR fields.

### Audit questions

- Are named ports the correct canonical improvement?

## [policy](../../documentation/reference/context/policy.md)

### Runtime IR implications to audit

- Mostly normalization; keep reverse feature membership efficient.

### Audit questions

- Can a real policy pack generate code without parsing raw IR storage conventions?
- Is any field here present only because the current IR happens to store it?
- Does any nested item need first-class selection of its own?

## [property.composite](../../documentation/reference/context/properties/composite.md)

### Runtime IR implications to audit

- Properties should gain universal metadata.
- Provide a consistent type projection for property/schema-backed fields.

### Audit questions

- Can a real property.composite pack generate code without parsing raw IR storage conventions?
- Is any field here present only because the current IR happens to store it?
- Does any nested item need first-class selection of its own?

## [property.enum](../../documentation/reference/context/properties/enum.md)

### Runtime IR implications to audit

- Properties should gain universal metadata.
- If `ordered=true`, canonical IR needs an explicitly preserved semantic order, not accidental map insertion order.

### Audit questions

- Can a real property.enum pack generate code without parsing raw IR storage conventions?
- Is any field here present only because the current IR happens to store it?
- Does any nested item need first-class selection of its own?

## [property.generic](../../documentation/reference/context/properties/generic.md)

### Runtime IR implications to audit

- Properties should gain universal metadata.

### Audit questions

- Can a real property.generic pack generate code without parsing raw IR storage conventions?
- Is any field here present only because the current IR happens to store it?
- Does any nested item need first-class selection of its own?

## [property.literal](../../documentation/reference/context/properties/literal.md)

### Runtime IR implications to audit

- Properties should gain universal metadata.
- Provide a canonical literal-kind inspection projection.

### Audit questions

- Can a real property.literal pack generate code without parsing raw IR storage conventions?
- Is any field here present only because the current IR happens to store it?
- Does any nested item need first-class selection of its own?

## [property.primitive](../../documentation/reference/context/properties/primitive.md)

### Runtime IR implications to audit

- Properties should gain universal semantic metadata.
- Consider normalizing primitive constraints canonically.

### Audit questions

- Can a real property.primitive pack generate code without parsing raw IR storage conventions?
- Is any field here present only because the current IR happens to store it?
- Does any nested item need first-class selection of its own?

## [property.record](../../documentation/reference/context/properties/record.md)

### Runtime IR implications to audit

- Properties should gain universal metadata.

### Audit questions

- Can a real property.record pack generate code without parsing raw IR storage conventions?
- Is any field here present only because the current IR happens to store it?
- Does any nested item need first-class selection of its own?

## [property.temporal](../../documentation/reference/context/properties/temporal.md)

### Runtime IR implications to audit

- Properties should gain universal metadata.
- Consider canonical normalization of temporal constraints.

### Audit questions

- Can a real property.temporal pack generate code without parsing raw IR storage conventions?
- Is any field here present only because the current IR happens to store it?
- Does any nested item need first-class selection of its own?

## [property.tuple](../../documentation/reference/context/properties/tuple.md)

### Runtime IR implications to audit

- Properties should gain universal metadata.

### Audit questions

- Can a real property.tuple pack generate code without parsing raw IR storage conventions?
- Is any field here present only because the current IR happens to store it?
- Does any nested item need first-class selection of its own?

## [property.union](../../documentation/reference/context/properties/union.md)

### Runtime IR implications to audit

- Properties should gain universal metadata.
- Audit how each member's discriminant value is canonically represented so packs never infer it.

### Audit questions

- Can a real property.union pack generate code without parsing raw IR storage conventions?
- Is any field here present only because the current IR happens to store it?
- Does any nested item need first-class selection of its own?

## [schema](../../documentation/reference/context/schema.md)

### Runtime IR implications to audit

- Resolve each field through `SemanticValueContext`; property/schema references must expose their authoritative full context contract without templates parsing pointer prefixes.

### Audit questions

- Is `schema.source` clearer than the current `projection` concept?
- Do proof packs need roles beyond request/response?
- Do templates need declared-vs-effective fields, or is effective meaning enough?

## [surface](../../documentation/reference/context/views/surface.md)

### Runtime IR implications to audit

- Current surface variants should gain universal metadata.
- Provide efficient reverse indexes for views/application membership.

### Audit questions

- Can a real surface pack generate code without parsing raw IR storage conventions?
- Is any field here present only because the current IR happens to store it?
- Does any nested item need first-class selection of its own?

## [view](../../documentation/reference/context/views/view.md)

### Runtime IR implications to audit

- Current `View` should gain universal metadata.
- View parts need stable canonical identities for selection/indexing.

### Audit questions

- Can a real view pack generate code without parsing raw IR storage conventions?
- Is any field here present only because the current IR happens to store it?
- Does any nested item need first-class selection of its own?

## [view.part](../../documentation/reference/context/views/part.md)

### Runtime IR implications to audit

- Give view parts stable identity and universal metadata.
- Operation port naming is required for readable form/action context.
- Audit whether `kind` should become a selection filter after proof packs.

### Audit questions

- Can a real view.part pack generate code without parsing raw IR storage conventions?
- Is any field here present only because the current IR happens to store it?
- Does any nested item need first-class selection of its own?

## [workflow](../../documentation/reference/context/workflow.md)

### Runtime IR implications to audit

- Add stable names to workflow ports.
- Ensure step identities are explicit, not map-key-only.
- Promote workflow.step to a subject only if proof packs generate artifacts per step.

### Audit questions

- Can a real workflow pack generate code without parsing raw IR storage conventions?
- Is any field here present only because the current IR happens to store it?
- Does any nested item need first-class selection of its own?
