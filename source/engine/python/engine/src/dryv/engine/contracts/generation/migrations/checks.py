"""Typed database CHECK meaning, never unchecked SQL strings."""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation
from typing import Literal, Self

from pydantic import Field, model_validator

from dryv.engine.contracts.semantic.foundation.common import ContractModel


def supported_ascii_pattern(pattern: str) -> bool:
    """Only reviewed ASCII patterns with stable meaning under the target's C collation."""
    if pattern == "^[a-z0-9]+([.-][a-z0-9]+)*$":
        return True
    matched = re.fullmatch(r"\^\[(?:0-9|0-9a-f|0-9A-F)\]\{([1-9][0-9]{0,2})\}\$", pattern)
    return matched is not None and int(matched[1]) <= 255


CheckOperator = Literal[
    "matches",
    "character-count",
    "element-count",
    "enum-array",
    "equal",
    "not-equal",
    "less-than",
    "less-than-or-equal",
    "greater-than",
    "greater-than-or-equal",
    "add",
    "subtract",
    "multiply",
    "divide",
    "and",
    "or",
    "not",
]


class CheckLiteral(ContractModel):
    kind: Literal["null", "string", "number", "boolean"]
    text: str = ""

    @model_validator(mode="after")
    def validate_literal(self) -> Self:
        if "\x00" in self.text:
            raise ValueError("database literals cannot contain NUL")
        if self.kind == "null" and self.text:
            raise ValueError("null literals have no text")
        if self.kind == "boolean" and self.text not in {"true", "false"}:
            raise ValueError("boolean literals must be true or false")
        if self.kind == "number":
            try:
                number = Decimal(self.text)
            except InvalidOperation as exc:
                raise ValueError("invalid numeric check literal") from exc
            if (
                not number.is_finite()
                or abs(number.adjusted()) > 1024
                or len(number.as_tuple().digits) > 1024
            ):
                raise ValueError("numeric literals must be finite and bounded")
        return self


class CheckNode(ContractModel):
    kind: Literal["field", "literal", "operation"]
    field: str | None = None
    literal: CheckLiteral | None = None
    operator: CheckOperator | None = None
    children: list[CheckNode] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_shape(self) -> Self:
        if self.kind == "field":
            if (
                not self.field
                or "\x00" in self.field
                or self.literal is not None
                or self.operator is not None
                or self.children
            ):
                raise ValueError("invalid field check node")
        elif self.kind == "literal":
            if (
                self.literal is None
                or self.field is not None
                or self.operator is not None
                or self.children
            ):
                raise ValueError("invalid literal check node")
        elif self.operator is None or self.field is not None or self.literal is not None:
            raise ValueError("invalid operation check node")
        elif self.operator in {"character-count", "element-count"}:
            if len(self.children) != 1 or self.children[0].kind != "field":
                raise ValueError("counts require one field")
        elif self.operator in {"matches", "enum-array"}:
            if len(self.children) < 2 or self.children[0].kind != "field":
                raise ValueError("constraint requires a field and a nonempty set of literals")
            values = []
            for item in self.children[1:]:
                if item.literal is None or item.literal.kind != "string":
                    raise ValueError("constraint requires string literals")
                values.append(item.literal.text)
            if self.operator == "matches" and (
                len(values) != 1 or not supported_ascii_pattern(values[0])
            ):
                raise ValueError(
                    "expected a fixed-width digit or hex pattern or separated ASCII name"
                )
        elif self.operator == "not" and len(self.children) != 1:
            raise ValueError("not requires one operand")
        elif (
            self.operator
            in {
                "equal",
                "not-equal",
                "less-than",
                "less-than-or-equal",
                "greater-than",
                "greater-than-or-equal",
            }
            and len(self.children) != 2
        ):
            raise ValueError("comparison requires two operands")
        elif self.operator != "not" and len(self.children) < 2:
            raise ValueError("operation requires at least two operands")
        return self


class CheckSnapshot(ContractModel):
    name: str = Field(min_length=1, max_length=63)
    rule: CheckNode

    @model_validator(mode="after")
    def bounded_rule(self) -> Self:
        if "\x00" in self.name:
            raise ValueError("constraint names cannot contain NUL")
        pending = [(self.rule, 0)]
        count = 0
        while pending:
            node, depth = pending.pop()
            count += 1
            if depth > 64 or count > 4096:
                raise ValueError("CHECK expressions support at most 64 levels and 4096 nodes")
            pending.extend((child, depth + 1) for child in node.children)
        return self
