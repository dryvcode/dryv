# 0024: Template Servers run over standard input and output

**Context.** Renderers were HTTP servers that the API launched on fixed ports, with a second stdio mode behind a variable. A product that ships the Engine must start them on a user's machine, where ports clash and only some runtimes are installed.

**Decision.**

- The renderers in this repository speak only the framed stdio protocol and serve no HTTP.
- A manifest entry declares one of `runtime` (`javascript` or `python`), `command`, or `url`. The API finds a runtime on the machine; no version is required up front, and a runtime is accepted when the server answers `info`.
- `url` remains for a Template Server a user runs and shares; the API reaches it over HTTP and never starts it.
- Mustache takes part in analysed generation: a section asks for its whole subtree.

**Consequences.** `stdio_command`, `DRYV_TEMPLATE_TRANSPORT`, the renderer ports and `--template-port-base` are gone. Discovery reports null addresses for a server the API started. The manifest changes in place under `v1alpha1` ([decision 0003](0003-evolve-v1alpha1-in-place.md)). JavaScript authoring and renderers use a runtime the user has; the Engine ships none.
