"""Literal interoperability, independently of the generated transport."""

from dryv_types.models import CoreNotice
from pydantic import TypeAdapter, ValidationError

wire = {
    "kind": "recorded",
    "entries": ["entry"],
    "detail": {"kind": "enabled", "value": False},
}
notice = TypeAdapter(CoreNotice)
assert (
    notice.dump_python(notice.validate_python(wire), by_alias=True, exclude_unset=True)
    == wire
)
for invalid in (
    dict(wire, kind="unknown"),
    {"kind": "recorded", "value": {"entries": ["entry"]}},
    dict(wire, entries=[]),
    dict(wire, extra=1),
):
    try:
        notice.validate_python(invalid)
    except ValidationError:
        continue
    raise AssertionError(invalid)
