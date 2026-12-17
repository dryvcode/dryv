# Changelog

## 0.2.0

- New `usecase` template, bound as `operation.usecase`: one typed async SQLAlchemy use case per HTTP read, `execute(input, caller)`, rendered from the operation's read plan (filters, conditions, text match, soft-delete live predicate, offset, page and keyset paging, `most`, one-row failure, grouped and distinct reads, dynamic sort, search and select, record scope and policy-sourced values from the typed `caller`). Anything else, including every write, stops generation with a message.
- Declares `read-bound`, `read-paging`, `operation-paging`, `list-filters`, `dynamic-reads`, `query-conditions`, `query-grouping` and `record-scope`.
- `tests/fixtures`: the contract, project and pytest suites (SQLite) the use cases are verified against with pyright.

## 0.1.3

- Select entities from one store and import their classes from the generated model index.

## 0.1.2

- Removed the literal `package.name`, which the manifest contract rejects; the pack could not be planned. Generated output is unchanged.

## 0.1.0

- Initial SQLAlchemy 2.1 declarative model package.
