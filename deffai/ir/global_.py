"""Global variable. Port of src/ir/global.ml."""
from __future__ import annotations

from dataclasses import dataclass

from .expr import Expr
from .type_ import Type


@dataclass(frozen=True)
class Global:
    name: str
    ty: Type
    value: Expr
