"""Generic graph interface. Port of src/analyzer/graph.ml (`module type S`).
Documentation only; `icfg` provides `fold`/`succ`/`pp`.
"""
from __future__ import annotations

from typing import Protocol


class Graph(Protocol):
    def pp(self, g) -> str: ...
    def fold(self, f, g, acc): ...
    def succ(self, bb, g) -> list: ...
