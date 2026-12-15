import { dryv, event, failure, operation, policy } from "@dryvcode/author";

const domain = dryv.group({ name: "behavior_metadata" });
const policies = domain.policies({
  Manage: policy()
    .custom()
    .role("authorization")
    .description("May manage the resource")
    .tags("security")
    .explain("security", "Requires a downstream implementation"),
});
const failures = domain.failures({
  Denied: failure("DENIED")
    .description("Access denied")
    .tags("public")
    .explain("hint", "Request access"),
});
const events = domain.events({
  Changed: event()
    .delivery("at-least-once")
    .live({ path: "/changes", policies: [policies.Manage], across: true })
    .description("Resource changed")
    .tags("audit")
    .explain("info", "Delivered downstream"),
});
domain.operations({
  Change: operation()
    .requires(policies.Manage)
    .failures(failures.Denied)
    .emits(events.Changed),
});
export default dryv.app({ name: "behavior_metadata" }).groups(domain);
