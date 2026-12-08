"""Typed snapshot boundary consumed by compiler entrypoints."""

from typing import Protocol

from dryv.author.contracts.snapshot import AuthorState


class CompilationRoot(Protocol):
    def snapshot(self) -> AuthorState: ...
