---
{
  id: DOC-AGENTS-TYPED-CONTRACTS,
  name: "Typed Python Contracts",
  type: documentation,
  extra: { status: locked, updated: 2026-09-25 },
}
---

# Typed Python Contracts

Dryv Python code must keep contract boundaries strongly typed.

## Rule

Never use a free `dict`, `dict[str, object]`, `dict[str, Any]`, `Mapping[str, object]`, or `Any` as an application or protocol contract.

Every known request, response, event, configuration envelope, and protocol message must have a named typed class shape.

Contract classes contain typed data and contract invariants only. They must not turn themselves into free dictionaries and must not parse untrusted JSON/YAML themselves.

## Runtime boundary

Untyped data is allowed only at the real I/O boundary where it is unavoidable, for example:

- `response.json()`;
- `json.loads(...)`;
- `yaml.safe_load(...)`.

Runtime parser code must immediately validate that untrusted value and return a known typed contract class.

The direction is:

```text
untrusted JSON / YAML
        ↓
runtime parser
        ↓
typed Dryv contract
        ↓
application logic
```

For outbound traffic:

```text
typed Dryv contract
        ↓
runtime encoder
        ↓
JSON text
        ↓
network
```

Encoders may construct transient JSON objects internally because serialization requires them, but those raw objects must never become the contract returned to or passed around by application code.

## Example

Wrong:

```python
def to_message(self) -> dict[str, object]:
    return {"type": "template.put", "templateId": self.template_id}
```

Correct:

```text
TemplatePut typed contract
        ↓
network encoder
        ↓
JSON text
```

Likewise, a server response must be parsed by runtime code into a typed `ServerInfo`, `SessionOpenResponse`, `FileChunk`, or another explicit contract before the rest of Dryv can use it.

## Design requirement

When a new boundary appears, define the real type first. Add a parser/encoder at the runtime edge second. Do not solve uncertainty by spreading dictionaries through the codebase.

## Root-based imports and editor diagnostics

Parent-relative imports are forbidden across maintained Python, TypeScript and JavaScript, including tests and fixtures. A Python sibling import such as `from .module import Name` or a JS/TS sibling import such as `from "./module.js"` is allowed. Imports that leave the current package directory use the complete Python package path or a configured project-root alias.

Run `bun run check:imports` to locate violations with file and line numbers. Ruff also enforces Python parent-import rejection through `TID252`. Run `bun run typecheck:python` to execute both mypy and Pyright for each maintained Python package. Pyright uses each package's interpreter and reports the same class of constructor/call diagnostics as Pylance. `bun run typecheck` includes the editor checks and import check.

For Pydantic fields whose Python and wire names differ, declare `validation_alias` and `serialization_alias`. Enable name and alias validation on the base contract. Construct typed models with the Python field name, and continue parsing and serializing canonical aliases at the boundary. This avoids a generated constructor signature that incorrectly requires a `$ref` keyword from Python callers.
