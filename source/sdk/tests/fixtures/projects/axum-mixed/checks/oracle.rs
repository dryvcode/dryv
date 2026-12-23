//! Independent outcome. Missing or faulty implementations cannot supply expectations.
mod adapter_lookup;
mod lookup;

fn main() {
    let rows =
        lookup::check(adapter_lookup::execute, "east".to_owned()).expect("bounded lookup failed");
    assert_eq!(rows.first().map(|row| row.code.as_str()), Some("east"));
    assert!(rows.iter().all(|row| row.code == "east"));
}
