"""Concrete abstract memory over the FLA value domain.
Port of transformer/absMemory.ml (`include AbstractMemory.Make(AbsValue)`).
"""
from __future__ import annotations

from deffai.analyzer.abstract_memory import AbstractMemory as _Base, Mem, MemBot
from deffai.fla import abs_value


class AbstractMemory(_Base):
    _dom = abs_value


__all__ = ["AbstractMemory", "Mem", "MemBot"]
