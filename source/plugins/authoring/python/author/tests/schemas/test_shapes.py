"""Standard shapes of a record are named projections derived from role words."""

from dryv.author import dryv, shapes
from dryv.author.modules.schema.fields import fields_of
from dryv.author.schema import helpers as sh
from dryv.author.storage import Storage


def _fields(schema: type[dryv.Schema]) -> list[str]:
    return list(fields_of(schema))


def test_a_record_derives_create_edit_read_key_and_query_shapes() -> None:
    group = dryv.Group("shapes")
    text = group.property("Text", dryv.Property.string())

    @group.schema("Draft")
    class Draft(dryv.Schema):
        id = dryv.field(text).system()
        title = dryv.field(text)
        language = dryv.field(text)
        secret = dryv.field(text).hidden()

        @classmethod
        def facets(cls) -> sh.Facets:
            return sh.Facets(storage=Storage().identity(cls.id))

    create = shapes.create(Draft)
    assert create.__name__ == "DraftCreate"
    assert set(_fields(create)) >= {"title", "language", "secret"}
    assert "id" not in _fields(create)
    assert "secret" not in _fields(shapes.read(Draft))
    assert set(_fields(shapes.key(Draft))) == {"id"}
    assert set(_fields(shapes.query(Draft, Draft.language))) == {"language"}
    assert shapes.create(Draft) is create
