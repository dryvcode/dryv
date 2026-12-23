# Rust JSON-RPC CLI commands

Each command has its own descriptor under the group and feature. The commands module registers them together.

Generates `<binary> <group> <operation> --field value` with clap from every rpc Operation. `command()` builds the tree, `request()` turns matches into a method and params, and `run()` sends them. Output formatting and terminal UI stay in your application. Fields that are not text, numbers or booleans are written as JSON, including nested records. For a schema input, use its field flags or pass the full record with `--input <JSON>`. Mixing the two forms is an error. Required fields stay required when using flags. If names collide with each other, `--help` or `--input`, use the JSON form.

## Local commands

Commands that run without the daemon, such as `daemon start`, belong to your application. Add them to a generated group and handle them before calling `run`:

```rust
let command = command("app")
    .mut_subcommand("daemon", |group| group.subcommand(clap::Command::new("start")));
let matches = command.get_matches();
match matches.subcommand() {
    Some(("daemon", daemon)) if daemon.subcommand_name() == Some("start") => start_daemon()?,
    _ => print(run(&connect().await?, &matches).await?),
}
```

## Cargo workspaces

Set `workspace_dependencies: true` when the generated crate is a workspace member. It then takes `dryv-jsonrpc-runtime` from the root `Cargo.toml`, so no dependency strings or relative paths are needed in `dryv.yaml`:

```toml
[workspace.dependencies]
dryv-jsonrpc-runtime = { path = "vendor/dryv/source/runtime/jsonrpc/rust" }
```
