"""Read-only adapter over an original llvmlite function (Phase-2 rebuild, P2.1).

The Phase-2 rebuild reconstructs a de-flattened function fresh with
`llvmlite.ir`, but it needs *stable* handles to the original function's
instructions, blocks and operands while it traverses the recovered CCM/CTG.
llvmlite `ValueRef`s are fine to hold, but the rebuild keys everything on the
SSA result name (unique per function) and on the LLVM block name (the `loc`),
so this module reads the original function once, assigns a running integer
`id` to every instruction, and builds the name/loc indexes the later passes
need.

Read-only: nothing here mutates the parsed module. Mirrors the llvmlite usage
conventions in `deffai.transform.transform` (block name fallback to "entry",
`value_kind.name` for operand classification, `str(v)` for the full text).
"""
from __future__ import annotations

from dataclasses import dataclass, field

from deffai.util import util


def value_name(v) -> str:
    """Stable SSA identifier from the printed text. Works for unnamed/numbered
    -O0 values (llvmlite `.name` is "" for them): an instruction prints
    "%N = ..." and its operand uses print the same defining text, so both yield
    "%N"; arguments print "i32 %0" consistently as def and as use."""
    return util.get_name(str(v))


def block_loc(v) -> str:
    """Block label from the printed text (matches transform._bbname): 'entry' for
    the unnamed entry, '8'/'13'/... for numbered blocks, names otherwise."""
    return util.get_bbname(str(v))


@dataclass
class OrigInstr:
    id: int
    opcode: str
    name: str           # result SSA name (no leading '%'), "" if the instr has no result
    type: object        # llvmlite TypeRef
    operands: list      # raw operand ValueRefs, in LLVM operand order
    text: str           # str(instr) — full textual IR of the defining instruction
    raw: object         # the underlying llvmlite ValueRef


@dataclass
class OrigBlock:
    loc: str                          # block name, or "entry" for the unnamed entry block
    instrs: list                      # list[OrigInstr], ALL instructions incl. the terminator
    terminator: OrigInstr             # the last instruction in the block


@dataclass
class OrigFn:
    name: str
    return_type: object               # llvmlite TypeRef
    args: list                        # raw argument ValueRefs
    blocks_by_loc: dict = field(default_factory=dict)   # loc -> OrigBlock
    def_by_name: dict = field(default_factory=dict)     # SSA result name -> defining OrigInstr


def _block_loc(block) -> str:
    return block_loc(block)


def _return_type(func_ref):
    """Return type of the function.

    Under opaque pointers `func_ref.type` is just `ptr`, so we read the
    function type via `global_value_type`; its elements are
    ``[return_type, arg0_type, ...]``.
    """
    fnty = func_ref.global_value_type
    return list(fnty.elements)[0]


def read_function(func_ref) -> OrigFn:
    """Index an original llvmlite function for the Phase-2 rebuild.

    Assigns each instruction a running `id` (stable for a given read), builds
    `blocks_by_loc` (every block, instrs incl. terminator) and `def_by_name`
    (only instructions that produce a named SSA value).
    """
    fn = OrigFn(
        name=func_ref.name,
        return_type=_return_type(func_ref),
        args=list(func_ref.arguments),
    )

    counter = 0
    for block in func_ref.blocks:
        instrs: list = []
        for lli in block.instructions:
            text = str(lli)
            # a value-producing instruction prints "%name = ..."; parse that name
            # from text (llvmlite `.name` is "" for unnamed/numbered -O0 results).
            name = value_name(lli) if "=" in text else ""
            oi = OrigInstr(
                id=counter,
                opcode=lli.opcode,
                name=name,
                type=lli.type,
                operands=list(lli.operands),
                text=text,
                raw=lli,
            )
            counter += 1
            instrs.append(oi)
            if oi.name:
                fn.def_by_name[oi.name] = oi

        loc = _block_loc(block)
        fn.blocks_by_loc[loc] = OrigBlock(
            loc=loc,
            instrs=instrs,
            terminator=instrs[-1] if instrs else None,
        )

    return fn


def classify_operand(op) -> tuple:
    """Classify a raw operand ValueRef by its `value_kind`.

    Returns one of:
      ("instr", name)   — result of another instruction (key by SSA name)
      ("arg", name)     — a function argument (key by name)
      ("block", name)   — a basic-block label operand (key by block name)
      ("global", name)  — a global variable (key by name)
      ("const", op)     — any constant / undef / other; carries the raw operand
    """
    kind = op.value_kind.name
    if kind == "instruction":
        return ("instr", value_name(op))
    if kind == "argument":
        return ("arg", value_name(op))
    if kind == "basic_block":
        return ("block", block_loc(op))
    if kind == "global_variable":
        return ("global", value_name(op))
    return ("const", op)
