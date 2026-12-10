# Store

A small shop that shows Dryv on something bigger than a to-do list: several domains, shared values, access rules, a transaction, and two applications from one contract. The contract is written entirely in **Python**; [`../todo`](../todo) is authored in **TypeScript**, so you can compare the two languages.

## Run it

From the repository root, after `bun run setup`:

```bash
bun run example:store            # http://127.0.0.1:8002  (API page: /docs)
```

You can browse and filter without signing in. Pick **Ada** or **Grace** in the header to order, and **Sam** to ship orders and add products.

> **Demo authentication only.** The three users are seeded and their tokens (`demo-ada`, `demo-grace`, `demo-staff`) are fixed strings. There are no passwords, expiry or signatures.

| Command                          | Does                                                     |
| -------------------------------- | -------------------------------------------------------- |
| `bun run example store generate` | Generate `_generated/` and build the page                |
| `bun run example store test`     | Generate, run the tests, type check the web code         |
| `bun run example store check`    | Check formatting, lint and types (`--fix` repairs style) |
| `bun run example store reset`    | Delete `_generated/` and the database                    |

Set `PORT` to use another port.

## Who wrote what

| Folder        | Written by | Content                                                          |
| ------------- | ---------- | ---------------------------------------------------------------- |
| `contracts/`  | You        | The contract. Every statement is commented: start at `author.py` |
| `app/`        | You        | SQL, the transaction, the access decision, wiring                |
| `web/`        | You        | The page, using the generated clients                            |
| `tests/`      | You        | Behaviour tests against the real application                     |
| `_generated/` | Dryv       | Never edit it; change the contract and generate again            |
| `.packs/`     | The runner | A copy of [`../packs`](../packs), refreshed on every run         |
| `data/`       | The app    | The SQLite database                                              |

## Two applications

[`contracts/author.py`](contracts/author.py) declares `shop` and `office`. [`dryv.yaml`](dryv.yaml) gives each its own output:

| Application | Serves                                      | Routes        | Generated into                               |
| ----------- | ------------------------------------------- | ------------- | -------------------------------------------- |
| `shop`      | browse, product, profile, order, own orders | `/shop/...`   | `_generated/shop`, `_generated/web/shop`     |
| `office`    | add product, order queue, ship              | `/office/...` | `_generated/office`, `_generated/web/office` |

Each gets only its own routers, services and client functions. Models, schemas, failures and the SQL schema are generated into both, because the two share the same groups. One FastAPI process ([`app/main.py`](app/main.py)) and one database serve both here.

## What the contract covers, and what actually runs

**Generated** means Dryv writes working code. **Handwritten** means the contract states it and a person implements it. **Declaration only** means it is recorded in the contract and _nothing runs_.

| Area                                   | Where                                                             | Runtime behaviour                                                                     |
| -------------------------------------- | ----------------------------------------------------------------- | ------------------------------------------------------------------------------------- |
| Reusable values, enums, generic page   | `contracts/shared/values.py`                                      | Generated                                                                             |
| Inheritance, constraints, invariants   | `contracts/catalog/schemas.py`                                    | Generated (API, browser, and `CHECK` in SQL for enums and the invariant)              |
| Queries, filters, pagination           | `contracts/catalog/operations.py`                                 | Routes and validation generated; **query handwritten**                                |
| Projections                            | `contracts/customers/schemas.py`                                  | Generated                                                                             |
| Authentication and policies            | `contracts/customers/policies.py`, `operations.py`, `app/auth.py` | Hook generated; **decision handwritten**. Policy rules are not evaluated              |
| Relations and composite keys           | `contracts/orders/schemas.py`                                     | Generated (SQLite foreign and primary keys)                                           |
| Declared failures                      | `contracts/*/operations.py`                                       | Exceptions, statuses and typed client results generated; **raising them handwritten** |
| Transaction (`PlaceOrderPlan`)         | `contracts/orders/operations.py`                                  | **Declaration only**; implemented by hand in `app/services/orders.py`                 |
| Events (`OrderPlaced`, `OrderShipped`) | `contracts/orders/workflows.py`                                   | **Declaration only**: nothing is published                                            |
| Workflow (`Fulfilment`)                | `contracts/orders/workflows.py`                                   | **Declaration only**: nothing runs it                                                 |
| Schedule (daily report)                | `contracts/orders/workflows.py`                                   | **Declaration only**: no timer exists                                                 |

## Things worth trying

- Order two Moss Caps. There is one, so the order fails with `OUT_OF_STOCK` and nothing in the database changes, including other lines of the same order.
- Add a field to `Product` in the contract, run `reset`, then `check`: the type checkers point at the handwritten code that needs updating. (There are no migrations, hence the reset.)
- Compare `_generated/shop/api/routes.md` with `_generated/office/api/routes.md`.

## Limits

- Generated service methods receive only the operation's input. `app/auth.py` hands the signed-in user to the services through a `ContextVar`.
- The services use blocking `sqlite3` calls inside `async` methods: fine for an example, not for load.
