"""Context interface for context-sensitive analysis. Port of
src/analyzer/context.ml (`module type S`). Documentation only — `deffai.fla.flactxt`
is the concrete implementation (`empty`/`apply`/`pp`).
"""
from __future__ import annotations

from typing import Protocol


class Context(Protocol):
    def empty(self): ...
    def apply(self, bb, succs: list, ctxt, mem) -> list: ...
    def pp(self, ctxt) -> str: ...
