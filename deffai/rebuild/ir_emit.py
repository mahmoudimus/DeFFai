"""Reconstruct LLVM types and instructions with `llvmlite.ir` (the IR builder).

llvmlite cannot clone/mutate a parsed module, so the de-flattened function is
built **fresh**: original instructions (read via `deffai.rebuild.origfn`, which
exposes the `OrigInstr` shape `.opcode/.name/.type/.operands/.text/.raw`) are
transpiled into new `llvmlite.ir` instructions through an `ir.IRBuilder`.

Two pieces here:
  * `to_ir_type(tref)` — map a `llvmlite.binding.TypeRef` to an `ir.Type`
    (LLVM 20 / opaque pointers).
  * `emit_instr(builder, orig, resolve)` — dispatch on `orig.opcode` and build
    the equivalent instruction, resolving operands through the caller-supplied
    `resolve` (for instruction/argument operands) and `const_of` (for constants).

Operand resolution is delegated: `resolve(operand) -> ir.Value` is provided by
the caller (it maps an ORIGINAL operand ValueRef to the new ir.Value via the
clone map). Constant operands never need the map, so they go through `const_of`.

llvmlite.ir quirks discovered (llvmlite 0.47, LLVM 20):
  * Opaque pointers: `ir.PointerType()` (no pointee). `builder.load` therefore
    needs the loaded type — pass `typ=` (signature `load(ptr, name='', align=None,
    typ=None)`); without it llvmlite raises on an opaque pointer.
  * `builder.gep(ptr, indices, source_etype=...)` similarly needs the source
    element type for opaque pointers; we pass `to_ir_type(orig.type)` as a best
    effort and fall back if the signature/element is unavailable.
  * `icmp_signed`/`icmp_unsigned` take a C-style comparison string ('==','!=',
    '<','>','<=','>='), NOT the LLVM predicate ('eq','slt',...). We map the LLVM
    predicate (parsed from `orig.text`) to that.
"""
from __future__ import annotations

import re

import llvmlite.ir as ir

try:  # origfn may not exist yet; classify by value_kind in that case
    from deffai.rebuild import origfn as _origfn
    _classify_operand = getattr(_origfn, "classify_operand", None)
except Exception:  # pragma: no cover - defensive
    _classify_operand = None


def log(msg: str) -> None:
    print(msg)


# Sentinel for `label` types, which are never emitted as values.
class _LabelType(ir.Type):
    def __str__(self) -> str:  # pragma: no cover - debugging aid
        return "label"


LABEL = _LabelType()


def to_ir_type(tref) -> ir.Type:
    """Map a llvmlite.binding TypeRef to an llvmlite.ir Type (LLVM 20)."""
    kind = tref.type_kind.name
    if kind == "integer":
        return ir.IntType(tref.type_width)
    if kind == "pointer":
        return ir.PointerType()  # opaque pointer (LLVM 20)
    if kind == "void":
        return ir.VoidType()
    if kind == "float":
        return ir.FloatType()
    if kind == "double":
        return ir.DoubleType()
    if kind == "array":
        els = list(tref.elements)
        elem = to_ir_type(els[0]) if els else ir.IntType(8)
        return ir.ArrayType(elem, tref.element_count)
    if kind in ("vector", "scalable_vector"):
        els = list(tref.elements)
        elem = to_ir_type(els[0]) if els else ir.IntType(8)
        return ir.VectorType(elem, tref.element_count)
    if kind == "label":
        return LABEL
    log(f"[ir_emit] unhandled type kind {kind}; falling back to i8")
    return ir.IntType(8)


# "i32 5", "i1 true", "i64 -3", "i1 false"  ->  (width, value)
_CONST_INT = re.compile(r"i(\d+)\s+(-?\d+|true|false)")


def const_of(op) -> ir.Constant:
    """Build an ir.Constant for a constant operand (currently constant_int)."""
    text = str(op).strip()
    m = _CONST_INT.search(text)
    if m is not None:
        width = int(m.group(1))
        tok = m.group(2)
        if tok == "true":
            value = 1
        elif tok == "false":
            value = 0
        else:
            value = int(tok)
        return ir.Constant(ir.IntType(width), value)
    # Not an integer constant we can parse: emit a typed undef so we never crash.
    log(f"[ir_emit] const_of could not parse {text!r}; emitting typed undef")
    return ir.Constant(to_ir_type(op.type), ir.Undefined)


_ALLOCA_TY = re.compile(r"alloca\s+([^,\n]+?)(?:,|$)")


def _parse_type_str(s: str) -> ir.Type:
    s = s.strip()
    m = re.fullmatch(r"i(\d+)", s)
    if m:
        return ir.IntType(int(m.group(1)))
    if s == "ptr" or s.endswith("*"):
        return ir.PointerType()
    if s == "float":
        return ir.FloatType()
    if s == "double":
        return ir.DoubleType()
    log(f"[ir_emit] _parse_type_str fallback for {s!r}; using i8")
    return ir.IntType(8)


def _parse_alloca_type(text: str) -> ir.Type:
    m = _ALLOCA_TY.search(text)
    return _parse_type_str(m.group(1)) if m else ir.IntType(8)


# Parse the LLVM predicate out of an `icmp <pred> ...` instruction text.
_ICMP_PRED = re.compile(r"icmp\s+(?:\w+\s+)*?(eq|ne|ugt|uge|ult|ule|sgt|sge|slt|sle)\b")

# LLVM predicate -> (is_signed, C-style comparison string for IRBuilder).
_ICMP_MAP = {
    "eq": (True, "=="),
    "ne": (True, "!="),
    "slt": (True, "<"),
    "sgt": (True, ">"),
    "sle": (True, "<="),
    "sge": (True, ">="),
    "ult": (False, "<"),
    "ugt": (False, ">"),
    "ule": (False, "<="),
    "uge": (False, ">="),
}

# binop opcode -> IRBuilder method name.
_BINOP = {
    "add": "add", "sub": "sub", "mul": "mul",
    "sdiv": "sdiv", "udiv": "udiv", "srem": "srem", "urem": "urem",
    "shl": "shl", "lshr": "lshr", "ashr": "ashr",
    "and": "and_", "or": "or_", "xor": "xor_",
}

# cast opcode -> IRBuilder method name.
_CAST = {"zext": "zext", "sext": "sext", "trunc": "trunc"}


def _is_constant_operand(op) -> bool:
    if _classify_operand is not None:
        try:
            # origfn.classify_operand returns (tag, payload); "const" is the
            # catch-all for constants/undef/etc.
            return _classify_operand(op)[0] == "const"
        except Exception:  # pragma: no cover - defensive
            pass
    return op.value_kind.name in ("constant_int", "constant_fp", "constant")


def _resolve_operand(op, resolve):
    """Constants -> const_of; instruction/argument operands -> caller resolve."""
    if _is_constant_operand(op):
        return const_of(op)
    return resolve(op)


def emit_instr(builder, orig, resolve):
    """Transpile one OrigInstr into a fresh ir.Value via `builder`.

    `resolve(operand) -> ir.Value` maps an ORIGINAL operand ValueRef to its new
    ir.Value. Returns the produced ir.Value, or None for value-less instructions
    (e.g. store). Unhandled opcodes return a typed undef and log a note.
    """
    opcode = orig.opcode
    ops = list(orig.operands)

    # Binary integer ops --------------------------------------------------
    if opcode in _BINOP:
        lhs = _resolve_operand(ops[0], resolve)
        rhs = _resolve_operand(ops[1], resolve)
        method = getattr(builder, _BINOP[opcode])
        return method(lhs, rhs, name=orig.name or "")

    # icmp ----------------------------------------------------------------
    if opcode == "icmp":
        m = _ICMP_PRED.search(orig.text)
        if m is None:
            log(f"[ir_emit] icmp predicate not found in {orig.text!r}; undef")
            return ir.Constant(to_ir_type(orig.type), ir.Undefined)
        signed, cmpstr = _ICMP_MAP[m.group(1)]
        lhs = _resolve_operand(ops[0], resolve)
        rhs = _resolve_operand(ops[1], resolve)
        cmp = builder.icmp_signed if signed else builder.icmp_unsigned
        return cmp(cmpstr, lhs, rhs, name=orig.name or "")

    # casts ---------------------------------------------------------------
    if opcode in _CAST:
        val = _resolve_operand(ops[0], resolve)
        method = getattr(builder, _CAST[opcode])
        return method(val, to_ir_type(orig.type), name=orig.name or "")

    # alloca --------------------------------------------------------------
    if opcode == "alloca":
        return builder.alloca(_parse_alloca_type(orig.text), name=orig.name or "")

    # load ----------------------------------------------------------------
    if opcode == "load":
        ptr = _resolve_operand(ops[0], resolve)
        try:
            return builder.load(ptr, name=orig.name or "", typ=to_ir_type(orig.type))
        except TypeError:  # older signature without `typ=`
            return builder.load(ptr, name=orig.name or "")

    # store ---------------------------------------------------------------
    if opcode == "store":
        val = _resolve_operand(ops[0], resolve)
        ptr = _resolve_operand(ops[1], resolve)
        return builder.store(val, ptr)

    # getelementptr -------------------------------------------------------
    if opcode == "getelementptr":
        ptr = _resolve_operand(ops[0], resolve)
        indices = [_resolve_operand(o, resolve) for o in ops[1:]]
        try:
            return builder.gep(ptr, indices, name=orig.name or "",
                               source_etype=to_ir_type(orig.type))
        except TypeError:  # older signature without `source_etype=`
            return builder.gep(ptr, indices, name=orig.name or "")

    # select --------------------------------------------------------------
    if opcode == "select":
        cond = _resolve_operand(ops[0], resolve)
        lhs = _resolve_operand(ops[1], resolve)
        rhs = _resolve_operand(ops[2], resolve)
        return builder.select(cond, lhs, rhs, name=orig.name or "")

    # phi -----------------------------------------------------------------
    if opcode == "phi":
        # Incomings are wired up later (add_incoming) by the caller.
        return builder.phi(to_ir_type(orig.type), name=orig.name or "")

    # call ----------------------------------------------------------------
    if opcode == "call":
        # Callee resolution is deferred (P2.x): emit a typed undef placeholder.
        log(f"[ir_emit] call not resolved yet ({orig.text!r}); emitting typed undef")
        return ir.Constant(to_ir_type(orig.type), ir.Undefined)

    # unhandled -----------------------------------------------------------
    log(f"[ir_emit] unhandled {opcode}")
    return ir.Constant(to_ir_type(orig.type), ir.Undefined)
