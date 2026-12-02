"""Static SDK consumer proof: response types follow the query selection."""

from dryv_client import (
    DryvClient,
    FolderRead,
    ListInput,
    LookupResult,
    Page,
    UpdateInput,
)
from dryv_client.operations.filesystem_update_folder import filesystem_update_folder
from dryv_client.operations.reference_list_schemes import reference_list_schemes
from dryv_client.operations.reference_lookup_value import (
    LookupValueInput,
    reference_lookup_value,
)


async def consume(
    client: DryvClient, patch: UpdateInput
) -> tuple[Page, LookupResult, FolderRead]:
    page = await reference_list_schemes(client, ListInput(limit=2, offset=0))
    lookup = await reference_lookup_value(
        client, LookupValueInput(scheme_code="status", value_code="active")
    )
    folder = await filesystem_update_folder(client, patch)
    return page, lookup, folder
