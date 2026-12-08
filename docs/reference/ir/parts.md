---
{
  id: DOC-REFERENCE-IR-PARTS,
  name: "Parts",
  type: documentation,
  extra:
    {
      status: implemented,
      updated: 2026-09-25,
      code: [source/engine/python/engine/src/dryv/engine/contracts/semantic],
    },
}
---

# Parts

## Meaning

A Part is a neutral semantic interaction building block owned by one View. A Part describes one focused interaction meaning without prescribing visual controls, layout, framework components, or styling.

Canonical Dryv does not use UI-widget vocabulary such as button, form, input, card, table, modal, or framework component as Part kinds. Those are template-pack concerns.

## Canonical kinds

`Part` is a closed tagged union:

- `present`
- `collect`
- `invoke`

The previous broad Part object with `presents`, `collects`, `invocation`, `contains`, `emits`, `reacts`, and `when` no longer exists.

## Present Part

A Present Part reads from one Operation output port.

```yaml
kind: present
collection: table
source:
  port:
    $ref: "#/operations/orders.GetOrder"
    direction: output
    index: 0
  select:
    - [id]
    - [status]
    - [customer, address, city]
```

`select` is optional. When omitted, the whole output value is presented.

`context` is optional. It supplies the source Operation's input fields from View context, so a View can show what an Operation returns for a value it holds (for example a detail View's identifier) without collecting it:

```yaml
kind: present
source:
  port:
    $ref: "#/operations/orders.GetOrder"
    direction: output
    index: 0
context:
  - target:
      $ref: "#/operations/orders.GetOrder"
      direction: input
      field: id
    source:
      $ref: "#/views/orders.OrderDetails"
      context: orderId
```

Runtime validation reuses the Invoke Part rules: every binding targets an input field of the source Operation, once; the context value belongs to the same View and has the input's type; and every required input field must be supplied. A Present Part without `context` is unchanged (its input may come from a Collect Part of the same View or from nothing).

`collection` is optional portable collection intent: `list` or `table`. It does not select a widget, component library or target-specific behavior.

Paths are semantic segment arrays, not dotted strings. Runtime validation resolves them through effective Schema or Composite Property meaning and rejects unknown or non-traversable paths.

## Collect Part

A Collect Part supplies one Operation input port from user-collected meaning, View context, or both.

```yaml
kind: collect
flow: overlay
target:
  port:
    $ref: "#/operations/orders.UpdateOrder"
    direction: input
    index: 0
  collect:
    - [notes]
  context:
    - path: [id]
      source:
        $ref: "#/views/orders.OrderDetails"
        context: orderId
```

`collect` uses semantic segment paths. Context bindings use typed `ViewContextRef` references.

Runtime validation requires:

- the target to be an Operation input port;
- every selected path to resolve against the input value;
- context references to belong to the same owning View;
- context value types to match their target input paths;
- user-collected and context-supplied paths not to overlap;
- overlapping context target paths to be rejected;
- all required input meaning to be satisfied whenever the input is partially supplied.

If `collect` and `context` are both omitted, the whole input value is collected.

`flow` is optional interaction intent: `inline`, `overlay`, or `destination`. It does not prescribe a modal, sheet, route or framework navigation primitive.

## Invoke Part

An Invoke Part invokes an Operation without collecting user input itself.

```yaml
kind: invoke
emphasis: danger
operation:
  $ref: "#/operations/orders.CancelOrder"
context:
  - target:
      $ref: "#/operations/orders.CancelOrder"
      direction: input
      index: 0
    source:
      $ref: "#/views/orders.OrderDetails"
      context: orderId
```

Every required Operation input port must be supplied explicitly from View context. Duplicate or foreign input-port bindings are invalid.

`emphasis` is optional action priority: `normal`, `primary`, or `danger`. Packs choose the concrete control and styling.

## Boundaries

Parts may reference Operations and View context and carry the closed interaction hints above. They do not own routes, addresses, surfaces, styling, concrete layout, navigation, Events, Policies, or other Parts.

Operations own behavior contracts. Views own interaction context and Part composition. Template packs decide how those meanings become concrete controls and components.
