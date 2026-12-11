"""Declarative normalization choices, never executable validators."""

from dryv.author.contracts.foundation.normalization import StringNormalizationState


class Normalize:
    @staticmethod
    def trim() -> StringNormalizationState:
        return StringNormalizationState()
