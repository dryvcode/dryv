"""Typed string authoring contracts and construction."""

from __future__ import annotations

from typing import cast

from dryv.author.contracts import (
    StringFormat,
)
from dryv.author.modules.foundation.core import AuthoringError
from dryv.author.modules.foundation.kind import StringKind
from dryv.author.modules.foundation.properties import prop
from dryv.author.modules.foundation.rules import Length, Pattern
from dryv.author.modules.foundation.values import StringSpec


class StringFactory:
    def __call__(
        self,
        *,
        kind: StringKind | type[StringKind] | None = None,
        length: Length | None = None,
        pattern: Pattern | None = None,
        description: str | None = None,
        min_length: int | None = None,
        max_length: int | None = None,
    ) -> StringSpec:
        if length is not None and (min_length is not None or max_length is not None):
            raise AuthoringError("Give length= or min_length=/max_length=, not both")
        if kind is not None and not (
            isinstance(kind, StringKind)
            or (isinstance(kind, type) and issubclass(kind, StringKind))
        ):
            raise AuthoringError(
                f"Property.string takes a string kind such as kind.Email, not {kind!r}"
            )
        if kind is None:
            value = prop.string()
            if min_length is not None or max_length is not None:
                value.length(min=min_length, max=max_length)
            spec = StringSpec(value)
        else:
            spec = cast("StringSpec", getattr(self, kind.factory)())
            if min_length is not None or max_length is not None:
                spec = spec.length(min=min_length, max=max_length)
        if length is not None:
            spec = spec.length(**length.given())
        if pattern is not None:
            spec = spec.pattern(**pattern.given())
        return spec if description is None else spec.description(description)

    def format(self, value: StringFormat) -> StringSpec:
        return StringSpec(prop.string.format(value))

    def uuid(self) -> StringSpec:
        return StringSpec(prop.string.uuid())

    def email(self) -> StringSpec:
        return self.format("email")

    def url(self) -> StringSpec:
        return self.format("url")

    def uri(self) -> StringSpec:
        return self.format("uri")

    def slug(self) -> StringSpec:
        return self.format("slug")

    def hostname(self) -> StringSpec:
        return self.format("hostname")

    def ip(self) -> StringSpec:
        return self.format("ip")

    def ipv4(self) -> StringSpec:
        return self.format("ipv4")

    def ipv6(self) -> StringSpec:
        return self.format("ipv6")

    def ulid(self) -> StringSpec:
        return self.format("ulid")

    def base64(self) -> StringSpec:
        return self.format("base64")

    def hex(self) -> StringSpec:
        return self.format("hex")

    def jwt(self) -> StringSpec:
        return self.format("jwt")

    def html(self) -> StringSpec:
        return self.format("html")

    def markdown(self) -> StringSpec:
        return self.format("markdown")

    def json(self) -> StringSpec:
        return self.format("json")

    def yaml(self) -> StringSpec:
        return self.format("yaml")

    def xml(self) -> StringSpec:
        return self.format("xml")

    def csv(self) -> StringSpec:
        return self.format("csv")

    def phone(self) -> StringSpec:
        return self.format("phone")

    def e164(self) -> StringSpec:
        return self.format("e164")

    def semver(self) -> StringSpec:
        return self.format("semver")

    def locale(self) -> StringSpec:
        return self.format("locale")

    def path(self) -> StringSpec:
        return self.format("path")

    def regex(self) -> StringSpec:
        return self.format("regex")
