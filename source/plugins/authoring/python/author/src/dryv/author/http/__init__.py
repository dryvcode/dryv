"""Public domain imports; configuration namespaces contain no app state."""

from dryv.author.http import status as status
from dryv.author.modules.composition.facets import HttpScope as HttpScope
from dryv.author.modules.composition.facets import HttpScope as Scope
from dryv.author.modules.interface.credentials import Bearer as Bearer
from dryv.author.modules.interface.credentials import Cookie as Cookie
from dryv.author.modules.interface.credentials import Credential as Credential
from dryv.author.modules.interface.facets import BODY as BODY
from dryv.author.modules.interface.facets import BRACKETS as BRACKETS
from dryv.author.modules.interface.facets import COMMA as COMMA
from dryv.author.modules.interface.facets import DEEP as DEEP
from dryv.author.modules.interface.facets import EPOCH as EPOCH
from dryv.author.modules.interface.facets import FLAT as FLAT
from dryv.author.modules.interface.facets import ISO as ISO
from dryv.author.modules.interface.facets import LINK_HEADER as LINK_HEADER
from dryv.author.modules.interface.facets import REPEAT as REPEAT
from dryv.author.modules.interface.facets import Etag as Etag
from dryv.author.modules.interface.facets import File as File
from dryv.author.modules.interface.facets import Http as Http
from dryv.author.modules.interface.facets import IfMatch as IfMatch
from dryv.author.modules.interface.facets import Named as Named
from dryv.author.modules.interface.facets import QueryStyle as QueryStyle
from dryv.author.modules.interface.facets import Representation as Representation
from dryv.author.modules.interface.facets import Req as Req
from dryv.author.modules.interface.facets import Request as Request
from dryv.author.modules.interface.facets import Res as Res
from dryv.author.modules.interface.facets import Response as Response
from dryv.author.modules.interface.facets import ResponseHeader as ResponseHeader
from dryv.author.modules.interface.facets import RestOf as RestOf
from dryv.author.modules.interface.facets import bytes_ as bytes_
from dryv.author.modules.interface.facets import csv as csv
from dryv.author.modules.interface.facets import event_stream as event_stream
from dryv.author.modules.interface.facets import http as _factory
from dryv.author.modules.interface.facets import json as json
from dryv.author.modules.interface.facets import json_lines as json_lines
from dryv.author.modules.interface.facets import json_seq as json_seq
from dryv.author.modules.interface.facets import named as named
from dryv.author.modules.interface.facets import problem as problem
from dryv.author.modules.interface.facets import representation as representation
from dryv.author.modules.interface.facets import response_header as response_header
from dryv.author.modules.interface.facets import text as text
from dryv.author.modules.interface.facets import xml as xml

get = _factory.get
post = _factory.post
put = _factory.put
patch = _factory.patch
delete = _factory.delete
head = _factory.head
options = _factory.options
trace = _factory.trace

__all__ = [
    "BODY",
    "BRACKETS",
    "COMMA",
    "DEEP",
    "EPOCH",
    "FLAT",
    "ISO",
    "LINK_HEADER",
    "REPEAT",
    "Bearer",
    "Cookie",
    "Credential",
    "Etag",
    "File",
    "Http",
    "HttpScope",
    "IfMatch",
    "Named",
    "QueryStyle",
    "Representation",
    "Req",
    "Request",
    "Res",
    "Response",
    "ResponseHeader",
    "RestOf",
    "Scope",
    "bytes_",
    "csv",
    "delete",
    "event_stream",
    "get",
    "head",
    "json",
    "json_lines",
    "json_seq",
    "named",
    "options",
    "patch",
    "post",
    "problem",
    "put",
    "representation",
    "response_header",
    "status",
    "text",
    "trace",
    "xml",
]
