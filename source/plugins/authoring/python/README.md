# Dryv Python Authoring

The Python authoring implementation is split into two separately maintained packages:

```text
plugins/authoring/python/
├── author/      # lightweight project-facing SDK: dryv-author
├── compiler/    # runnable provider/compiler: dryv-compiler
└── dryv.author.yaml
```

`author/` owns typed Python builders, declaration structures, references, composition helpers, and lightweight construction checks. It does not depend on the Dryv runtime and does not compile or serialize Runtime IR.

`compiler/` depends on `dryv-author` and `packaging`; the published compiler does not require the Engine. It executes Python authoring entrypoints, validates author/compiler compatibility, performs authoring-level validation and reference resolution, compiles declarations into canonical Runtime IR records, and exposes those records through the Dryv Authoring Protocol. Integration tests and the optional local validation helper use Engine-owned canonical contracts and validation.

## Python namespace and installation

The distributions remain independently installable. Their Python imports share a native
namespace, without a shared `dryv/__init__.py`:

| Distribution    | Python import           |
| --------------- | ----------------------- |
| `dryv-author`   | `dryv.author`           |
| `dryv-compiler` | `dryv.compiler`         |
| `dryv`          | `dryv.engine`           |
| `dryv-api`      | `dryv.api`              |
| `dryv-jinja`    | `dryv.templating.jinja` |

Installing the author does not install the Engine or network API. Each wheel owns only its
component subtree and its own typing marker. No legacy import aliases are installed. Use
`author.py` for project entrypoints: a local `dryv.py` can shadow the shared namespace.

Run `bun run check:python-packages` from the repository root to check wheel contents,
isolated installations, compiler subprocess capture, resource loading, CLI entrypoints,
both author/Engine installation orders and uninstall isolation.

The boundary is:

```text
user Python source
    ↓
dryv-author
    ↓
typed authored declarations
    ↓
dryv-py
    ↓
Dryv Authoring Protocol
    ↓
Runtime canonical validation
```

The four version families are independent: author SDK, compiler, Dryv Authoring Protocol, and Runtime IR.
