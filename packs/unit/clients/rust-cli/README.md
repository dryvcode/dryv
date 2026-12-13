# Rust JSON-RPC CLI commands

Generates `<binary> <group> <operation> --field value` with clap from every rpc Operation. `command()` builds the tree, `request()` turns matches into a method and params, and `run()` sends them. Output formatting and terminal UI stay in your application. Fields that are not text, numbers or booleans are written as JSON, and a schema input is passed whole as `--input`.
