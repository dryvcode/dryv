"""Typed policy roles; selecting a role does not authorize an operation."""

from dryv.author.contracts.foundation.vocabulary import PolicyRole

AUTHENTICATION = PolicyRole.AUTHENTICATION
AUTHORIZATION = PolicyRole.AUTHORIZATION
OWNERSHIP = PolicyRole.OWNERSHIP
RATE = PolicyRole.RATE
FEATURE_FLAG = PolicyRole.FEATURE_FLAG

__all__ = ["AUTHENTICATION", "AUTHORIZATION", "FEATURE_FLAG", "OWNERSHIP", "RATE"]
