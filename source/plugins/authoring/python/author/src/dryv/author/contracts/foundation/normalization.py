"""Explicit value normalization metadata; application execution belongs to consumers."""

from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True, slots=True)
class StringNormalizationState:
    trim: Literal[True] = True
