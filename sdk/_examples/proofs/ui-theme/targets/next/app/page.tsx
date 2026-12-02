"use client";

// Research probe: target representation, not canonical Dryv vocabulary.
type User = { id: string; displayName: string; status: "active" | "suspended" };
type ProbeState = "loading" | "empty" | "ready" | "validation-error" | "operation-error" | "success";

const roles = {
  contentPrimary: "var(--content-primary)",
  surfaceBackground: "var(--surface-background)",
  surfaceElevated: "var(--surface-elevated)",
  actionPrimary: "var(--action-primary)",
  actionDanger: "var(--action-danger)",
  borderDefault: "var(--border-default)",
  focusIndicator: "var(--focus-indicator)",
} as const;

export function UsersProof({ users, state = "ready" }: { users: readonly User[]; state?: ProbeState }) {
  const empty = state === "empty" || users.length === 0;
  return (
    <main data-proof="users-list create-user navigation responsive-master-detail" style={{ color: roles.contentPrimary, background: roles.surfaceBackground }}>
      <nav aria-label="Primary"><a href="#users">Users</a><a href="#create">Create user</a></nav>
      <section aria-labelledby="users-heading" style={{ background: roles.surfaceElevated, border: `1px solid ${roles.borderDefault}` }}>
        <header><h1 id="users-heading">Users</h1><button style={{ background: roles.actionPrimary }}>Create user</button></header>
        {state === "loading" && <p role="status">Loading users…</p>}
        {empty && <p>No users yet.</p>}
        {state === "operation-error" && <p role="alert">Users could not be loaded.</p>}
        {!empty && <table><thead><tr><th>Name</th><th>Status</th><th>Action</th></tr></thead><tbody>{users.map((user) => <tr key={user.id}><td>{user.displayName}</td><td>{user.status}</td><td><button style={{ color: roles.actionDanger }}>Suspend</button></td></tr>)}</tbody></table>}
      </section>
      <dialog open={state === "validation-error"} aria-labelledby="create-title"><form><h2 id="create-title">Create user</h2><label>Display name<input required aria-invalid="true" /></label><p role="alert">Display name is required.</p><button style={{ background: roles.actionPrimary }}>Save</button></form></dialog>
      {state === "success" && <p role="status">User created.</p>}
    </main>
  );
}
