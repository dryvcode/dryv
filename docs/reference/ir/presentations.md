---
{
  id: DOC-REFERENCE-IR-PRESENTATIONS,
  name: "Presentations",
  type: documentation,
  extra:
    {
      status: implemented,
      updated: 2026-09-25,
      code: [source/engine/python/engine/src/dryv/engine/contracts/semantic],
    },
}
---

# Presentations

## Meaning

A Presentation connects one owning View to a reusable Surface. It is intentionally lightweight and has no independent canonical identity outside that View.

## Canonical shape

Presentations live under Views:

```yaml
views:
  orders.OrderDetails:
    presentations:
      web:
        surface:
          $ref: "#/surfaces/web"
        layout: master-detail
        peers:
          - $ref: "#/views/orders.OrderList"
      mobile:
        surface:
          $ref: "#/surfaces/mobile"
```

The local map key identifies the presentation within its owning View.

A View Presentation contains:

- required `surface`.
- optional `layout`: `flow` or `master-detail`;
- optional `peers`, permitted and required only for `master-detail`.

Runtime validation requires Surface and peer View references to resolve. It rejects peers on non-master-detail layouts and master-detail layouts without peers.

## Removed root model

The following old model no longer exists:

- root `presentations` registry;
- `PresentationRef`;
- Presentation Group membership;
- Presentation parent chains;
- `WebPathAddress`;
- `CliCommandAddress`;
- `AppRouteAddress`;
- generic Presentation `Address`;
- Feature presentation membership;
- Application presentation membership;
- standalone authoring `presentation` records.

There is no compatibility loader or compiler translation for those shapes.

## Surfaces

Surfaces remain reusable root declarations. Canonical Surface kinds are:

- `web`;
- `mobile`;
- `desktop`;
- `cli`;
- `embedded`.

A Surface may carry Group membership and description. It represents a broad semantic interaction environment rather than a framework implementation.

## Routing and navigation

Routing/address semantics are intentionally not preserved from the removed root Presentation model. Application destinations may select a View and one of its local Presentation names, and Application transitions connect those destinations.

Template packs map destinations, transitions, Views and Surfaces to framework routes or navigation stacks. Concrete route strings and stack operations are not canonical Runtime IR meaning.

## Boundaries

Parts describe local interaction meaning. Views compose Parts and own context. View-local Presentations bind those Views to Surfaces.

Concrete components, styling, breakpoint behavior, routing implementation, and generated file structure remain template-pack concerns.
