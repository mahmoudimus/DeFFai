"""Thin shim over llvmlite isolating all LLVM-read quirks.

The OCaml lifter mixes structured queries (`classify_type`, `integer_bitwidth`,
`icmp_predicate`) with text parsing of `string_of_llvalue`. llvmlite's
`str(ValueRef)` reproduces the same textual format (an instruction-valued operand
prints its full defining instruction; an argument prints `"<ty> %name"`), so the
text parsers in `deffai.util.util` port directly onto `value_text`.

LLVM version note: llvmlite here is LLVM 20 (opaque pointers — a pointer type
prints as `ptr`). The OCaml's typed-pointer element types are not recoverable,
but `Type.get_bitwidth(Pointer) == 8` regardless, so the analysis is unaffected;
`Pointer` is lifted as `Pointer(Void)`. See docs/port-notes.md.
"""
from __future__ import annotations

import llvmlite.binding as llvm
from llvmlite.binding import TypeKind, ValueKind

__all__ = [
    "llvm", "TypeKind", "ValueKind",
    "parse_assembly", "parse_bitcode",
    "value_text", "opcode", "operands", "num_operands", "type_of",
    "value_kind", "vname",
]


def parse_assembly(text: str):
    return llvm.parse_assembly(text)


def parse_bitcode(data: bytes):
    return llvm.parse_bitcode(data)


def value_text(v) -> str:
    return str(v)


def opcode(v) -> str:
    return v.opcode


def operands(v) -> list:
    return list(v.operands)


def num_operands(v) -> int:
    return len(list(v.operands))


def type_of(v):
    return v.type


def value_kind(v):
    return v.value_kind


def vname(v) -> str:
    return v.name
