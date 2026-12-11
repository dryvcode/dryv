# Troubleshoot a generation or example failure

Read the failing stage and diagnostic before changing code. Keep the smallest reproducer and the generated/source evidence until you understand the failure. Do not remove a test, loosen a contract or relabel a supported feature as unsupported to make checks green.

| Symptom                                                 | Check and next step                                                                                                                      |
| ------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------- |
| Example says compilers are missing                      | Run `bun run setup` from the repository root                                                                                             |
| Example says it needs a Git checkout                    | Clone the repository; the runner uses Git to enumerate project resources                                                                 |
| Application port is occupied                            | Stop its owner or set `PORT=9000` for the example command                                                                                |
| An explicitly configured Engine is unavailable          | Start that Engine or correct `DRYV_API_URL`/`--api`; explicit URLs are not replaced automatically                                        |
| A backend template cannot find Liquid                   | Use the source-checkout renderer composition; the published Engine image does not bundle Liquid                                          |
| Generation reports unsupported input                    | Read the owning pack's limits; retain the named item and diagnostic before proposing support                                             |
| Web output contains literal/doc markers                 | File actions did not complete; web finalization is required, so investigate the failed action rather than typechecking unfinished output |
| A final dependency/typecheck action fails               | Inspect its tool output and project dependency ranges; generation may already have written files                                         |
| Strict example check reports stale generated output     | Compare your contract/template changes and output; regenerate deliberately, without hand editing `_generated/`                           |
| A changed SQLite field still has the old database shape | Examples have no migrations; reset deletes all example data, so use it only when that loss is acceptable                                 |
| Access returns 401 or 403                               | Inspect the handwritten authorization hook; a Policy declaration is not its implementation                                               |

Use `bun run example todo why _generated/api/models/priority.py` after generation to inspect provenance, and `bun run example todo test` to reproduce runtime failures. Replace `todo` with `store` where appropriate. `bun run check:examples` runs the broader clean-generation checks.

## Report a useful gap

Include the commit, tool versions, exact command, smallest contract/configuration, diagnostic and whether the failure occurred during compilation, Engine validation, planning, rendering, actions or application execution. A renderer failure should retain its template identity and source location when provided; an artifact explanation can include authored origin. Do not infer unsupported provenance that the evidence does not contain.

Example work cannot silently change Engine, plugins, CI or contract versions. Report that need and obtain approval for the expanded scope. See [the example rules](../../../../examples/AGENTS.md) and [contributor entrypoint](../../../../CONTRIBUTING.md).
