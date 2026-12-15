import {
  dryv,
  event,
  failure,
  field,
  operation,
  policy,
  property,
  schema,
  storage,
  transactionQuery,
} from "@dryvcode/author";

const g = dryv.group({ name: "teams" }).facets({ storage: { store: "main" } });
const v = g.properties({ Id: property.string.uuid() });
const policies = g.policies({ Member: policy().provides({ tenant: v.Id }) });
const failures = g.failures({ Missing: failure("MISSING") });
const owner = { policy: policies.Member, name: "tenant" };
const stored = (table: string) => ({
  storage: storage(table).store("main").primaryKey("id"),
});
const models = g.schemas({
  Invitation: schema({ id: field(v.Id), tenant: field(v.Id) })
    .role("entity")
    .facets(stored("invitations"))
    .ownedBy("tenant", owner),
  Membership: schema({ id: field(v.Id), tenant: field(v.Id) })
    .role("entity")
    .facets(stored("memberships"))
    .ownedBy("tenant", owner),
  Request: schema({ id: field(v.Id) }),
  Answer: schema({ id: field(v.Id), tenant: field(v.Id) }),
});
const joined = g.events({
  Joined: event().payload(models.Answer).delivery("at-least-once"),
});
const limited = (record: typeof models.Invitation) => [
  { target: record.fields.tenant, source: owner },
];
const accept = transactionQuery({ store: "main" })
  .input(models.Request)
  .output(models.Answer)
  .steps((tx) => {
    const invite = tx.get("invite", models.Invitation, {
      where: { id: tx.input.id },
      missing: failures.Missing,
      scope: limited(models.Invitation),
    });
    const member = tx.create("member", models.Membership, {
      set: {
        id: invite.id,
        tenant: tx.policy(policies.Member, "tenant"),
      },
    });
    tx.delete("used", models.Invitation, {
      where: { id: invite.id },
      missing: failures.Missing,
      scope: limited(models.Invitation),
    });
    tx.emit("announce", joined.Joined, {
      id: member.id,
      tenant: member.tenant,
    });
    return { id: member.id, tenant: member.tenant };
  });
const queries = g.queries({ Accept: accept });
g.operations({
  Run: operation()
    .input(models.Request)
    .output(models.Answer)
    .query(queries.Accept)
    .requires(policies.Member)
    .failures(failures.Missing)
    .emits(joined.Joined),
});
export default dryv.app({ name: "teams" }).groups(g).stores({ main: {} });
