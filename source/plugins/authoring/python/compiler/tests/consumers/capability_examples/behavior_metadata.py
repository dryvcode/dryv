"""Behavior roles and metadata describe contracts; they never supply implementations."""

from dryv.author import dryv
from dryv.author.policy.role import AUTHORIZATION

domain = dryv.Group("behavior_metadata")
Manage = (
    domain.policy("Manage", custom=True)
    .role(AUTHORIZATION)
    .description("May manage the resource")
    .tags("security")
    .notes(dryv.Note.Kind.SECURITY, "Requires a downstream implementation")
)
Denied = (
    domain.failure("Denied", "DENIED")
    .description("Access denied")
    .tags("public")
    .notes(dryv.Note.Kind.ADVICE, "Request access")
)
Changed = domain.event(
    "Changed",
    dryv.Event()
    .delivery(dryv.GUARANTEED)
    .live("/changes", Manage, across=True)
    .description("Resource changed")
    .tags("audit")
    .notes(dryv.Note.Kind.NOTE, "Delivered downstream"),
)
Change = domain.operation(
    "Change", dryv.Operation().requires(Manage).failures(Denied).emits(Changed)
)
app = dryv.App("behavior_metadata").groups(domain)
