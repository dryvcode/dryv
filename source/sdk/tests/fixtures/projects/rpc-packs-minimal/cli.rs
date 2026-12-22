use fixture_cli::{command, request};
use serde_json::json;

#[test]
fn schema_flags_and_json_send_the_same_request() {
    let parse = |args: &[&str]| {
        command("fixture")
            .arg(
                clap::Arg::new("json")
                    .long("json")
                    .global(true)
                    .action(clap::ArgAction::SetTrue),
            )
            .try_get_matches_from(
                ["fixture", "files", "write"]
                    .into_iter()
                    .chain(args.iter().copied()),
            )
    };
    for args in [
        &["--state", "ready"][..],
        &["--input", r#"{"state":"ready"}"#],
        &["--input", r#"{"state":"ready"}"#, "--json"],
    ] {
        let matches = parse(args).expect("valid write");
        assert_eq!(
            request(&matches).unwrap(),
            ("files.write", json!({"state":"ready"}))
        );
    }
    let both = parse(&["--state", "ready", "--last-state", "ready"]).unwrap();
    assert_eq!(
        request(&both).unwrap().1,
        json!({"state":"ready","last_state":"ready"})
    );
    assert!(parse(&[]).is_err());
    assert!(parse(&["--last-state", "ready"]).is_err());
    assert!(parse(&["--state", "unknown"]).is_err());
    assert!(parse(&["--input", "{}", "--state", "ready"]).is_err());
    assert!(request(&parse(&["--input", "{"]).unwrap()).is_err());
}
