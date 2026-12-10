# 0021: Python authoring design

Status: accepted. Historical implementation review: [Python authoring review](../archive/python-authoring-review.md).

Python authoring uses native typed declarations, schema classes, typed builders and explicit composition, compiling through the existing Authoring Protocol to canonical Runtime IR. Runtime IR remains the sole semantic authority. Python APIs provide early construction and typing feedback without replacing final Engine validation.

The compiler consumer fixtures preserve independent expected behavior and negative typing cases. The runnable public consumer is [Store](../../../examples/store/README.md). Current use belongs in the [Python guide](../../documentation/guides/authoring/python.md) and [API reference](../../documentation/reference/authoring/python.md).

The historical review includes experiments, interim acceptance states and unimplemented proposals. Those are not additional supported APIs. A new semantic change requires explicit approval and evidence across consumers; it must not be inferred from an old design sketch.

The [current API review matrices](../../contributing/development/python-authoring-review.md) are maintained separately and remain regression checked.
