"""Binary/unary operators. Port of src/ir/op.ml."""
from __future__ import annotations

import enum


class Op(enum.Enum):
    FNeg = "FNeg"
    Add = "Add"
    FAdd = "FAdd"
    Sub = "Sub"
    FSub = "FSub"
    Mul = "Mul"
    FMul = "FMul"
    SDiv = "SDiv"
    UDiv = "UDiv"
    FDiv = "FDiv"
    SRem = "SRem"
    URem = "URem"
    FRem = "FRem"
    Shl = "Shl"
    LShr = "LShr"
    AShr = "AShr"
    And = "And"
    Or = "Or"
    Xor = "Xor"

    def to_string(self) -> str:
        return _TO_STRING[self]

    def pp(self) -> str:
        return self.to_string()

    def __str__(self) -> str:
        return self.to_string()


_TO_STRING = {
    Op.FNeg: "-.",
    Op.Add: "+",
    Op.FAdd: "+.",
    Op.Sub: "-",
    Op.FSub: "-.",
    Op.Mul: "*",
    Op.FMul: "*.",
    Op.SDiv: "sdiv",
    Op.UDiv: "udiv",
    Op.FDiv: "/.",
    Op.SRem: "srem",
    Op.URem: "urem",
    Op.FRem: "%.",
    Op.Shl: "<<",
    Op.LShr: "lshr",
    Op.AShr: "ashr",
    Op.And: "&",
    Op.Or: "|",
    Op.Xor: "xor",
}
