"""Function. Port of src/ir/function.ml."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from . import cfg as cfg_mod
from .metadata import Metadata, Empty


@dataclass(frozen=True)
class Function:
    function_name: str
    cfg: dict
    params: tuple = ()
    metadata: Metadata = Empty
    entry: str = ""

    def __hash__(self):  # cfg dict is unhashable; Function is not used as a key
        raise TypeError("Function is not hashable")


def iter(f: Callable[[str], None], func: Function) -> None:
    cfg_mod.iter_from_entry(f, func.entry, func.cfg)
