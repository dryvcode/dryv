"""What a request does with properties its schema does not know: `unknown = KEEP`."""

from typing import Literal

REJECT: Literal["reject"] = "reject"
STRIP: Literal["strip"] = "strip"
KEEP: Literal["keep"] = "keep"

__all__ = ["KEEP", "REJECT", "STRIP"]
