"""Comparison predicates. Port of src/ir/cond.ml."""
from __future__ import annotations

import enum


class Cond(enum.Enum):
    Eq = "Eq"
    Ne = "Ne"
    Ugt = "Ugt"
    Ult = "Ult"
    Sgt = "Sgt"
    Sge = "Sge"
    Slt = "Slt"
    Sle = "Sle"
    Uge = "Uge"
    Ule = "Ule"

    def to_string(self) -> str:
        return _TO_STRING[self]

    def pp(self) -> str:
        return self.to_string()

    def __str__(self) -> str:
        return self.to_string()


_TO_STRING = {
    Cond.Eq: "eq",
    Cond.Ne: "ne",
    Cond.Ugt: "ugt",
    Cond.Uge: "uge",
    Cond.Ult: "ult",
    Cond.Ule: "ule",
    Cond.Sgt: "sgt",
    Cond.Sge: "sge",
    Cond.Slt: "slt",
    Cond.Sle: "sle",
}
