---
{
  id: DOC-REFERENCE-DECISIONS-0010-AUTHORITY-BOUNDARIES,
  name: "0010: Machine authority belongs to the Client",
  type: documentation,
  extra: { status: locked, updated: 2026-09-25 },
}
---

# 0010: Machine authority belongs to the Client

**Context.** Dryv must run locally, remotely, in editors and in playgrounds without changing behaviour.

**Decision.** Only Clients touch the caller's machine: filesystem, processes, packages, Git, approvals. The Engine works on a virtual workspace and _requests_ environment facts. The API transports. Template Servers render hermetic snapshots. A path in a virtual workspace is data, not permission.

**Consequences.** The same Engine contract serves the CLI, VS Code, a web app, agents and CI. After authoring completes, Runtime continues from the build it holds instead of sending IR back to the Client ([execution](../../guide/concepts/execution.md)).
