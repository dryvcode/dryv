# dryv-compiler

Compiles your `dryv-author` definitions into Dryv's canonical Runtime IR. You normally never call it yourself: the `dryv` CLI and the VS Code extension run it for you.

## Install

```bash
uv add --dev dryv-author dryv-compiler      # or: pip install dryv-author dryv-compiler
npm install -g @dryvcode/cli
```

Requires Python 3.11+.

## Use

1. Write definitions with [`dryv-author`](https://pypi.org/project/dryv-author/) and expose a `dryv.app(...)` in `author.py`.
2. Point `dryv.yaml` at it (`type: python`) and run `dryv build`, or `dryv validate` to also check against the engine.

To check the setup by hand:

```bash
dryv-py doctor ./author.py
```

This release works with `dryv-author` `>=0.1.0,<0.2`.

## Troubleshooting

| Symptom                        | Fix                                                          |
| ------------------------------ | ------------------------------------------------------------ |
| Author missing or incompatible | `uv add --dev -U dryv-author dryv-compiler`                  |
| `DRYV_TRUST_REQUIRED`          | Run `dryv trust` once in the project                         |
| Compile error                  | `dryv-py compile ./author.py` shows it with source locations |

Docs: https://docs.dryvcode.com · Built-in guides: `dryv docs authoring`
