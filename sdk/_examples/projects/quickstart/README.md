# Quickstart project

The smallest project the Engine accepts: one Runtime IR file (`dryv.ir.yaml`), one local pack
(`packs/validation`) that plans one text file per schema, rendered by the Jinja template server, and the
`dryv.yaml` that wires them together.

It needs no CLI. Start the Engine (`bun run dev`) and send the project to it:

```bash
python3 scripts/engine_sample.py sdk/_examples/projects/quickstart          # validate, then plan
python3 scripts/engine_sample.py sdk/_examples/projects/quickstart --raw    # print the raw JSON replies
```

The script reads every file under the directory, sends them as the request's in-memory workspace to
`POST /v1/validate` and `POST /v1/plan`, and prints the diagnostics and the planned artifacts
(`generated/user.txt` and `generated/account.txt`). Nothing is written to disk.
