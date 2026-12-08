---
{
  id: DOC-REFERENCE-IR-EXAMPLE-SYNTHESIS,
  name: "Synthesised examples",
  type: documentation,
  extra:
    {
      status: draft,
      updated: 2026-12-05,
      code:
        [
          source/engine/python/engine/src/dryv/engine/modules/semantic/example_synthesis.py,
        ],
    },
}
---

# Synthesised examples

`schema.example` is one valid value of a schema. A property that has an authored `examples` entry always supplies that value. Only when a property has none does the Engine synthesise a witness from the property's format and constraints. The rules are the same for every project, they use no clock and no randomness, and the same IR always gives the same value. `schema.example_sources` says, per field, whether a value was authored, an enum's first value, or synthesised, and by which rule (see [schema context](../context/schema.md)).

A value is never guessed. It is checked against every constraint it was built from, and when a constraint cannot be read or met the property gets no value; a schema with such a required field has `example` null.

| Property                      | Value                                                                                                                                                                                                                | Rule                                |
| ----------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------- |
| string, `format`              | One fixed witness per format (`uuid`, `ulid`, `email` `user@example.com`, `url`, `ipv4`, `country-code`, `semver` and the rest of the format list). `jwt` has none. Kept only if it fits `length` and `pattern`.     | `format:<name>`                     |
| string, `text`                | The word `example` repeated and cut to a length inside `length` (at least one character).                                                                                                                            | `text`, `length`                    |
| string, `pattern.match`       | A witness read from the regular expression (first alternative, first class member, the fewest repeats then stretched to reach `length`). Lookarounds, back-references and conditionals have no witness.              | `pattern:match`                     |
| string, `starts` / `ends`     | The first prefix and suffix joined, padded to the minimum length.                                                                                                                                                    | `pattern:affix`                     |
| string, `allow`               | The first allowed entry that satisfies the other constraints.                                                                                                                                                        | `pattern:allow`                     |
| number                        | The lowest allowed value: the range minimum (rounded up for integers), else 1 clamped to the range. Raised to a multiple of `multiple_of`, limited by `bits` and `unsigned`, and by decimal `precision` and `scale`. | `number:<kind>`                     |
| boolean                       | `true`.                                                                                                                                                                                                              | `boolean`                           |
| enum                          | The first value.                                                                                                                                                                                                     | origin `enum-value`                 |
| temporal                      | A fixed ISO 8601 value per kind (`instant` `2026-01-15T10:30:00Z`, with the fraction its `precision` asks for). An absolute `range` uses its minimum, else its maximum.                                              | `temporal:<kind>`, `temporal:range` |
| temporal with `past`/`future` | None: the rule depends on the current time.                                                                                                                                                                          |                                     |
| temporal range by expression  | None: the bound is a named expression.                                                                                                                                                                               |                                     |

Whole-schema authored examples still come first when they satisfy the schema's invariants. Optional, nullable, generated and array fields are left out of the derived value, as before. The synthesis is cached per property object and runs only when a template asks for `schema.example` or `schema.example_sources`.

When a rule asks for a strict order (`greater-than`, `less-than`) between two fields whose synthesised values are equal, the value of one field moves by one step (number +1, date or date-time +1 day) in the direction that satisfies the rule, but only if it still meets that property's own bounds. If no move works the schema has no derived example.
