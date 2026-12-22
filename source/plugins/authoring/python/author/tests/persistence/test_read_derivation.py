"""B02: deriving a read leaves the read it came from, and any registered consumer, unchanged."""

from typing import Any

from dryv.author import dryv
from dryv.author.contracts import QueryState


def _setup() -> tuple[dryv.Group, Any]:
    group = dryv.Group("derive_reads")
    text = group.property("Text", dryv.Property.string())

    @group.schema("Session")
    class Session(dryv.Schema):
        title = dryv.Field(text)
        state = dryv.Field(text)

    return group, Session


def _state(app: dryv.App, name: str) -> QueryState:
    found = next(item.state for item in app.snapshot().declarations if item.name == name)
    assert isinstance(found, QueryState)
    return found


def test_where_order_and_most_return_new_reads() -> None:
    _, Session = _setup()
    base = dryv.Read(Session)
    assert base.where(lambda row, _: ()) is not base
    assert base.order(lambda row: ()) is not base
    assert base.most(5) is not base
    assert base.raw is not base.most(5).raw
    assert base.raw.ref() != base.most(5).raw.ref()


def test_branches_and_registered_consumer_do_not_affect_each_other() -> None:
    for register_first in (True, False):
        group, Session = _setup()
        base = dryv.Read(Session).most(10).select(Session.title)

        def narrowed(item: dryv.Read = base, schema: Any = Session) -> dryv.Read:
            return item.where(lambda row, _: (row.field(schema.state).literal("open"),))

        if register_first:
            group.read("Base", base)
        expired = narrowed()
        recent = base.most(3)
        if not register_first:
            group.read("Base", base)
        group.read("Expired", expired)
        group.read("Recent", recent)
        app = dryv.App("derive").groups(group)
        assert _state(app, "Base").where == ()
        assert _state(app, "Base").most == 10
        assert len(_state(app, "Expired").where) == 1
        assert _state(app, "Expired").most == 10
        assert _state(app, "Recent").where == ()
        assert _state(app, "Recent").most == 3
