# MongoDB reference execution

This reference pack consumes the same canonical persistence plans as SQL packs, but executes
native MongoDB aggregation pipelines and driver sessions. Explicit schema-to-collection mappings
keep physical layout outside authored domain meaning. Typed custom participants receive a native
`MongoUnitOfWork`, never a SQL query interface. Isolation must be unspecified or snapshot;
read concern snapshot and write concern majority apply to the whole transaction. Savepoints and
SQL isolation requirements fail explicitly. No stored-function or synchronous all-write-trigger
support is advertised.

Use the companion `mongodb-objects` pack for observed collection/view lifecycle and
`mongodb-execution` for durable workflow participants. Managed hooks share the business session;
all-write after-commit reactions checkpoint change-stream tokens with durable jobs. A parked
reaction resumes only its retained token after authorization; history loss requires reviewed
recovery rather than an implicit new starting point. See the portable database proof and task
TSK-070F4E661262 for executed evidence.

Source and test checks must pass before live tests. Use an owned disposable replica set and a
random database; never point the proof at an application database. Effects persistence receives
one native session and runs before commit; invalidations run after commit. Idempotency receipts
include input, operation and trusted policy scope. MongoDB transient transaction labels restart
the outer unit within its budget; unknown commit results retry commit without replaying its body.
