# Dryv Python Authoring

The Python authoring implementation is split into two separately maintained packages:

```text
plugins/authoring/python/
├── author/      # lightweight project-facing SDK: dryv-author
├── compiler/    # runnable provider/compiler: dryv-compiler
└── dryv.author.yaml
```

`author/` owns typed Python builders, declaration structures, references, composition helpers, and lightweight construction checks. It does not depend on the Dryv runtime and does not compile or serialize Runtime IR.

`compiler/` depends directly on `dryv-author` and the canonical Dryv runtime contracts. It executes Python authoring entrypoints, validates author/compiler compatibility, performs authoring-level validation and reference resolution, compiles declarations into canonical Runtime IR records, and exposes those records through the Dryv Authoring Protocol.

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
