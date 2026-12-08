from __future__ import annotations

from dryv.engine.modules.generation.context.projection import (
    NameProjector,
    RequestedField,
    object_to_json,
    project_semantic_link,
    semantic_link_source,
)


def _name_request() -> RequestedField:
    return RequestedField(
        name="name",
        collection=False,
        requested=False,
        subtree=False,
        children=(
            RequestedField("camel", False, True, False, ()),
            RequestedField("qualified", False, True, False, ()),
        ),
    )


def test_name_projection_computes_only_requested_variants() -> None:
    projected = NameProjector().project("billing.InvoiceItem", _name_request())
    assert object_to_json(projected) == {
        "camel": "invoiceItem",
        "qualified": "billing.InvoiceItem",
    }


def test_semantic_link_projection_is_bounded() -> None:
    request = RequestedField(
        name="target",
        collection=False,
        requested=False,
        subtree=False,
        children=(
            RequestedField("id", False, True, False, ()),
            _name_request(),
            RequestedField("subject", False, True, False, ()),
        ),
    )
    projected = project_semantic_link(
        semantic_link_source("#/schemas/billing.Invoice"),
        request,
        NameProjector(),
    )
    assert object_to_json(projected) == {
        "id": "#/schemas/billing.Invoice",
        "name": {
            "camel": "invoice",
            "qualified": "billing.Invoice",
        },
        "subject": "schema",
    }
