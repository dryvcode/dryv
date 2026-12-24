use fixture_shared::models::{CatalogDetail, CatalogLabel, CatalogNotice};
use fixture_types::models::RecordsWrapper;
use serde_json::{from_value, json, to_value};

#[test]
fn nested_fields_have_the_providers_type() {
    let raw = json!({"entry":{
        "main":{"title":"front"},
        "labels":[{"title":"back"}],
        "detail":{"kind":"enabled","value":true}
    }});
    let value: RecordsWrapper = from_value(raw.clone()).unwrap();
    assert_eq!(to_value(&value).unwrap(), raw);
    let _: CatalogLabel = value.entry.main;
    let _: Option<CatalogLabel> = value.entry.other;
    let _: Vec<CatalogLabel> = value.entry.labels;
    let _: CatalogDetail = value.entry.detail;
}

#[test]
fn internal_tag_is_a_sibling_of_payload_fields() {
    for kind in ["added", "removed"] {
        let raw = json!({"kind":kind,"title":"front"});
        let value: CatalogNotice = from_value(raw.clone()).unwrap();
        assert_eq!(to_value(value).unwrap(), raw);
    }
    for malformed in [
        json!({"kind":"unknown","title":"front"}),
        json!({"kind":"added","value":{"title":"front"}}),
        json!({"kind":"added","title":""}),
    ] {
        assert!(from_value::<CatalogNotice>(malformed).is_err());
    }
}
