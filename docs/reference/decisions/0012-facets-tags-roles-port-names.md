---
{
  id: DOC-REFERENCE-DECISIONS-0012-FACETS-TAGS-ROLES-PORT-NAMES,
  name: "0012: Operation facets, universal tags, roles, named ports",
  type: documentation,
  extra: { status: locked, updated: 2026-09-25 },
}
---

# 0012: Operation facets, universal tags, roles, named ports

**Context.** The pack contract (decision 0006) locked classifiers the IR couldn't represent. Operation reachability was stored as named `exposures`, many subjects had no tags, schemas had no role, and ports were positional only.

**Decision.**

- **Operation facets.** `Operation.exposures` becomes `Operation.facets` with at most one entry per kind: `facets.http`, `facets.websocket`, `facets.rpc`, `facets.schedule`. The facet key is the kind, so there's no `kind` field inside a facet. Pack `facet: http|websocket|rpc|schedule` filters match directly.
- **Universal tags.** Every selectable subject carries `tags` and `explanations`: all properties, schemas, expressions, policies, failures, events, operations, views, view parts, workflows and surfaces.
- **Roles.** Each subject has at most one optional `role`, and roles drive what packs generate:

  | Subject   | Roles                                                                                                   |
  | --------- | ------------------------------------------------------------------------------------------------------- |
  | Schema    | `entity`, `value`, `request`, `response`, `command`, `query`, `filter`, `event`, `view-model`, `config` |
  | Operation | `create`, `update`, `delete`, `detail`, `list`, `search`, `validate`, `transform`, `action` (unchanged) |
  | View      | `list`, `detail`, `form`, `dashboard`, `wizard`, `search`                                               |
  | Policy    | `authentication`, `authorization`, `ownership`, `rate`, `feature-flag`                                  |
  | Event     | `domain`, `integration`, `notification`                                                                 |
  | Workflow  | `saga`, `process`, `approval`, `scheduled`                                                              |

- **Named ports.** Operation and workflow ports can carry an optional `name` (`{name: user, value: …}`). Port references stay positional (`direction` + `index`).
- **Scope facets.** Group and application scopes use `facets.http.root` instead of `exposures.http.root`. Operation paths stay local; packs compose full routes from the application root, the group chain and the operation path.
- **View-part references.** A part is referenced as `{$ref: '#/views/X', part: name}`.

**Consequences.** This is a breaking `v1alpha1` change made in place (decision 0003): the engine, both authors, the examples and the context vocabulary change together. Pack `role` filters become available for every subject listed above.
