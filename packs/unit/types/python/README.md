# Python Types

Generates the `dryv_types` package: one Pydantic model per Schema, an `Enum` per enum, a discriminated union per union property, a typed `dict` per record property and a constrained alias per named primitive. Import from `dryv_types.models`.

With `representation: internal`, each member references a schema. The tag and schema fields appear in the same object. By default a union is carried as `{"<discriminant>": "<member>", "value": ...}`. Each member is a class named after the union and the member, imported from the union's own module, such as `dryv_types.models.core_identifier_union`. An optional field that is not set is left out of the output.

| Input                 | Default      | Meaning                                           |
| --------------------- | ------------ | ------------------------------------------------- |
| `package_name`        | `dryv-types` | Distribution name; the import name stays the same |
| `deny_unknown_fields` | `false`      | Reject fields the contract does not declare       |

Patterns declared on a primitive beyond its format are not checked yet.
