"""Standard shapes of a stored record, derived as named projections.

`shapes.create(Draft)`, `shapes.edit(Draft)`, `shapes.read(Draft)`, `shapes.key(Draft)` and
`shapes.query(Draft, Draft.language)` are the projections `DraftCreate`, `DraftEdit`, `DraftRead`,
`DraftKey` and `DraftQuery`.
"""

from dryv.author.modules.schema.shapes import create as create
from dryv.author.modules.schema.shapes import edit as edit
from dryv.author.modules.schema.shapes import key as key
from dryv.author.modules.schema.shapes import query as query
from dryv.author.modules.schema.shapes import read as read

__all__ = ["create", "edit", "key", "query", "read"]
