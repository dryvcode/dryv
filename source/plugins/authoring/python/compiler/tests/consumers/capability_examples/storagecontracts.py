"""Explicit storage indexes and query-backed views using public declarations."""

from dryv.author import dryv
from dryv.author.schema import Field, Schema
from dryv.author.schema import helpers as sh
from dryv.author.storage import Storage

storage = dryv.Group("storagecontracts")
Id = storage.property("Id", dryv.Property.string.uuid())
Text = storage.property("Text", dryv.Property.string())


class Database(dryv.Stores):
    main = dryv.Store("main", description="Primary records")


@storage.schema("Document")
class Document(Schema):
    id = Field(Id)
    title = Field(Text)
    slug = Field(Text).nullable()

    @classmethod
    def facets(cls) -> sh.Facets:
        return sh.Facets(
            storage=Storage("documents")
            .namespace("content")
            .identity(cls.id)
            .index(cls.title, name="TitlePrefix", operator_class="text_pattern_ops")
            .index(cls.title, name="TitleSearch", method="gin", text_search="english")
            .index(cls.slug, name="UniqueSlug", unique=True, nulls_not_distinct=True),
            views=(
                Storage.View("DocumentTitles", query=Titles),
                Storage.View(
                    "MaterializedTitles",
                    query=Titles,
                    namespace="reporting",
                    lifecycle="objects",
                    materialized=True,
                ),
            ),
        )


Titles = storage.read("Titles", dryv.Read(Document).most(100).select(Document.id, Document.title))


@storage.schema("TitleReport", query=Titles)
class TitleReport(Schema):
    @classmethod
    def facets(cls) -> sh.Facets:
        # A query-backed view does not imply a table, store access or an implementation.
        return sh.Facets(views=(Storage.View("TitleReport", query=Titles),))


app = dryv.App("storagecontracts").groups(storage).stores(Database)
