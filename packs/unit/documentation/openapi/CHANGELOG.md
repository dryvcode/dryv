# Changelog

## 0.1.6

- Show the read bound (`most`) and read paging from `operation.read`.
- Document roles, notes, lineage, owner assignment, operation paging, read plans (most, paging, filters, dynamic reads), soft delete, lookups and filename/mediatype fields as x-dryv extensions.

## 0.1.5

- Render nested arrays and composite fields through bounded Jinja context requests.

## 0.1.4

- The OpenAPI document no longer calls `list.append`, which template analysis rejects.

## 0.1.3

- Removed the literal `package.name`, which the manifest contract rejects; the pack could not be planned. Generated output is unchanged.

## 0.1.2

- Several fields bound to the body are described as one object; one duplicate media type entry was emitted per field before.

## 0.1.0

- Initial OpenAPI 3.1 document and referenced JSON Schema package.
- Uses canonical effective HTTP paths from Engine derived context.
