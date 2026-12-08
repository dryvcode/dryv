"""Declaration-kind handles. Raw SDK references remain inside the adapter."""

from dataclasses import dataclass
from typing import Generic, TypeVar

import dryv.author as author

from .contexts import Context
from .foundation import Property, Schema

T = TypeVar("T")
C = TypeVar("C", bound=Context, covariant=True)

InputSchema = TypeVar("InputSchema", bound=Schema)
OutputSchema = TypeVar("OutputSchema", bound=Schema)


@dataclass(frozen=True)
class Failure:
    ref: author.Ref


@dataclass(frozen=True)
class Policy(Generic[C]):
    ref: author.Ref
    context: type[C]


@dataclass(frozen=True)
class Expression(Generic[C]):
    ref: author.Ref
    context: type[C]


@dataclass(frozen=True)
class ReadHandle:
    ref: author.Ref


@dataclass(frozen=True)
class TransactionHandle(Generic[InputSchema, OutputSchema]):
    ref: author.Ref


@dataclass(frozen=True)
class Computation(Generic[C, T]):
    ref: author.Ref
    context: type[C]
    output: Property[T]
