"""Typed custom implementation over generated contracts; source remains outside canonical IR."""

from dryv_client import CreateInput, ItemRead


def custom_publication(value: CreateInput) -> ItemRead:
    return ItemRead(id=value.id, value=value.value)


assert custom_publication(CreateInput(id="portable", value="custom")).value == "custom"
