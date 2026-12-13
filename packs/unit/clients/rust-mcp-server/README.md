# Rust MCP server

Generates an MCP server over newline-delimited JSON. Set the `operations` input to the rpc methods agents may call; only those are exposed, and an unknown method stops the build. `serve()` takes an initialized daemon connection, a reader and a writer. A schema input is described by its fields; nested values are left open and validated by the daemon.
