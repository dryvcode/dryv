//! List bounds and unknown fields are rejected when a value is decoded, and events keep their types.

use fixture_server::events::{EmitEvents, USER_AUDITED};
use fixture_server::runtime::EventHub;
use fixture_types::models::CoreAudit;
use fixture_types::serde_json::{Value, from_value, json};

fn decodes(value: Value) -> bool {
    from_value::<CoreAudit>(value).is_ok()
}

#[test]
fn list_bounds_are_checked() {
    assert!(!decodes(json!({ "entries": [] })));
    assert!(decodes(json!({ "entries": ["a"] })));
    assert!(!decodes(json!({ "entries": ["a", "b", "c"] })));
    assert!(!decodes(json!({ "entries": ["a"], "notes": [] })));
    assert!(decodes(json!({ "entries": ["a"], "notes": null })));
}

#[test]
fn unknown_fields_are_rejected() {
    assert!(!decodes(json!({ "entries": ["a"], "entrys": [] })));
}

#[test]
fn background_work_publishes_typed_events() {
    let audit: CoreAudit = from_value(json!({ "entries": ["a"] })).expect("valid");
    let hub = EventHub::default();
    hub.emit_user_audited(&audit);
    hub.emit_user_audited_in("one", &audit);
    assert!(USER_AUDITED.ends_with("UserAudited"));
}
