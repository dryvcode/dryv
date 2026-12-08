"""Typed string authoring contracts and construction."""

from __future__ import annotations

from dryv.author.contracts import (
    StringFormat,
)
from dryv.author.modules.foundation.properties import prop
from dryv.author.modules.foundation.values import PropertySpec


class StringFactory:
    def __call__(
        self, *, min_length: int | None = None, max_length: int | None = None
    ) -> PropertySpec[str]:
        value = prop.string()
        if min_length is not None or max_length is not None:
            value.length(min=min_length, max=max_length)
        return PropertySpec(value)

    def format(self, value: StringFormat) -> PropertySpec[str]:
        return PropertySpec(prop.string.format(value))

    def uuid(self) -> PropertySpec[str]:
        return PropertySpec(prop.string.uuid())

    def email(self) -> PropertySpec[str]:
        return self.format("email")

    def url(self) -> PropertySpec[str]:
        return self.format("url")

    def uri(self) -> PropertySpec[str]:
        return self.format("uri")

    def slug(self) -> PropertySpec[str]:
        return self.format("slug")

    def hostname(self) -> PropertySpec[str]:
        return self.format("hostname")

    def ipv4(self) -> PropertySpec[str]:
        return self.format("ipv4")

    def ipv6(self) -> PropertySpec[str]:
        return self.format("ipv6")

    def ulid(self) -> PropertySpec[str]:
        return self.format("ulid")

    def base64(self) -> PropertySpec[str]:
        return self.format("base64")

    def hex(self) -> PropertySpec[str]:
        return self.format("hex")

    def jwt(self) -> PropertySpec[str]:
        return self.format("jwt")

    def html(self) -> PropertySpec[str]:
        return self.format("html")

    def markdown(self) -> PropertySpec[str]:
        return self.format("markdown")

    def json(self) -> PropertySpec[str]:
        return self.format("json")

    def yaml(self) -> PropertySpec[str]:
        return self.format("yaml")

    def xml(self) -> PropertySpec[str]:
        return self.format("xml")

    def csv(self) -> PropertySpec[str]:
        return self.format("csv")

    def phone(self) -> PropertySpec[str]:
        return self.format("phone")

    def e164(self) -> PropertySpec[str]:
        return self.format("e164")

    def semver(self) -> PropertySpec[str]:
        return self.format("semver")

    def locale(self) -> PropertySpec[str]:
        return self.format("locale")

    def path(self) -> PropertySpec[str]:
        return self.format("path")

    def regex(self) -> PropertySpec[str]:
        return self.format("regex")
