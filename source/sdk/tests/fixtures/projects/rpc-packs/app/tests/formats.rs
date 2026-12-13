//! Each checked string format accepts a valid value and rejects an invalid one.

use fixture_types::models::*;

#[test]
fn string_formats_are_validated() {
    assert!(CoreSemverValue::new(r"1.2.3-rc.1".into()).is_ok(), "semver");
    assert!(CoreSemverValue::new(r"1.2".into()).is_err(), "semver");
    for bad in ["01.2.3", "1.2.3-alpha..beta", "1.2.3-01", "1.2.3+"] {
        assert!(CoreSemverValue::new(bad.into()).is_err(), "{bad}");
    }
    assert!(CoreSemverValue::new("0.1.0+build.01".into()).is_ok(), "semver build");
    assert!(CoreEmailValue::new(r"a@b.co".into()).is_ok(), "email");
    assert!(CoreEmailValue::new(r"a@b".into()).is_err(), "email");
    assert!(CoreUrlValue::new(r"https://x.dev/a".into()).is_ok(), "url");
    assert!(CoreUrlValue::new(r"x.dev".into()).is_err(), "url");
    assert!(CoreUriValue::new(r"urn:a:b".into()).is_ok(), "uri");
    assert!(CoreUriValue::new(r"no scheme".into()).is_err(), "uri");
    assert!(CoreHostnameValue::new(r"api.x.dev".into()).is_ok(), "hostname");
    assert!(CoreHostnameValue::new(r"-bad.dev".into()).is_err(), "hostname");
    assert!(CoreIpv4Value::new(r"10.0.0.1".into()).is_ok(), "ipv4");
    assert!(CoreIpv4Value::new(r"300.0.0.1".into()).is_err(), "ipv4");
    assert!(CoreIpv6Value::new(r"::1".into()).is_ok(), "ipv6");
    assert!(CoreIpv6Value::new(r"1.2.3.4".into()).is_err(), "ipv6");
    assert!(CoreE164Value::new(r"+254700000000".into()).is_ok(), "e164");
    assert!(CoreE164Value::new(r"0700".into()).is_err(), "e164");
    assert!(CoreSlugValue::new(r"a-b-1".into()).is_ok(), "slug");
    assert!(CoreSlugValue::new(r"A b".into()).is_err(), "slug");
    assert!(CoreHexColorValue::new("#0af".into()).is_ok(), "hex-color");
    assert!(CoreHexColorValue::new("#zz0".into()).is_err(), "hex-color");
    assert!(CoreBase64Value::new(r"aGk=".into()).is_ok(), "base64");
    assert!(CoreBase64Value::new(r"a".into()).is_err(), "base64");
    assert!(CoreHexValue::new(r"0fA9".into()).is_ok(), "hex");
    assert!(CoreHexValue::new(r"0g".into()).is_err(), "hex");
    assert!(CoreUlidValue::new(r"01ARZ3NDEKTSV4RRFFQ69G5FAV".into()).is_ok(), "ulid");
    assert!(CoreUlidValue::new(r"short".into()).is_err(), "ulid");
    assert!(CoreJwtValue::new(r"a.b.c".into()).is_ok(), "jwt");
    assert!(CoreJwtValue::new(r"a.b".into()).is_err(), "jwt");
    assert!(CoreMimeTypeValue::new(r"text/plain; charset=utf-8".into()).is_ok(), "mime-type");
    assert!(CoreMimeTypeValue::new(r"text".into()).is_err(), "mime-type");
    assert!(CoreLocaleValue::new(r"en_KE".into()).is_ok(), "locale");
    assert!(CoreLocaleValue::new(r"e".into()).is_err(), "locale");
    assert!(CoreLanguageTagValue::new(r"en-KE".into()).is_ok(), "language-tag");
    assert!(CoreLanguageTagValue::new(r"1".into()).is_err(), "language-tag");
    assert!(CoreCountryCodeValue::new(r"KE".into()).is_ok(), "country-code");
    assert!(CoreCountryCodeValue::new(r"ke".into()).is_err(), "country-code");
    assert!(CoreCurrencyCodeValue::new(r"KES".into()).is_ok(), "currency-code");
    assert!(CoreCurrencyCodeValue::new(r"KE".into()).is_err(), "currency-code");
}
