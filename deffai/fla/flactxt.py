"""FLA dispatcher context. Port of transformer/flaCtxt2.ml.

A context is an ordered list of *frames* (most-recent first), bounded to `size`
(= the `k` context-sensitivity depth). Each frame maps `bb_name -> elt` where
`elt` is `Cond(str)` (the switch case taken) or `Empty`. The whole thing is an
immutable, structurally-hashable value type because CCM/CTG/States and the
rebuild all use it as a map/set key.

Internal representation: `frames` is a tuple of frames; each frame is a tuple of
`(key, elt)` pairs sorted by key (so equality/hash mirror OCaml `Map` structural
compare, which is key-order-independent).

Globals `fname`, `size`, `ctxt_val`, `label`, `current` mirror the OCaml refs.
`pp` assigns short labels to bb-name strings on first sight via `label`/`current`
(stateful, as in the OCaml).
"""
from __future__ import annotations

from dataclasses import dataclass

from deffai.ir import expr as expr_mod
from deffai.ir import term as term_mod
from deffai.ir.basicblock import Basicblock
from deffai.ir.expr import ConstInt


# --- elements --------------------------------------------------------------- #
class Elt:
    __slots__ = ()


@dataclass(frozen=True)
class Cond(Elt):
    s: str


@dataclass(frozen=True)
class _Empty(Elt):
    pass


Empty = _Empty()


# --- context value type ----------------------------------------------------- #
@dataclass(frozen=True)
class FlaCtxt:
    frames: tuple = ()


def _frame_of(d: dict) -> tuple:
    return tuple(sorted(d.items(), key=lambda kv: kv[0]))


# --- globals (OCaml refs) --------------------------------------------------- #
fname: str = ""
size: int = 2
ctxt_val: str = ""
label: dict = {}
current: int = 1


def reset() -> None:
    global fname, size, ctxt_val, label, current
    fname = ""
    size = 2
    ctxt_val = ""
    label = {}
    current = 1


def set_size(n: int) -> None:
    global size
    size = n


def empty() -> FlaCtxt:
    return FlaCtxt(())


def _create_alphabet_generator() -> str:
    global current
    result = str(current)
    current += 1
    return result


def pp(ctxt: FlaCtxt) -> str:
    global label
    out = ""
    for frame in ctxt.frames:
        for (s, elt) in frame:
            if s in label:
                n = label[s]
            else:
                n = _create_alphabet_generator()
                label[s] = n
            out += f"({n}"
            match elt:
                case _Empty():
                    out += "empty)"
                case Cond(s=cs):
                    out += f":{cs})"
    return out


def pp_elt(elt: Elt) -> str:
    match elt:
        case _Empty():
            return "  empty  "
        case Cond(s=s):
            return s


def get_tf(ctxt: FlaCtxt) -> bool:
    value = None
    for (_, elt) in ctxt.frames[0]:
        match elt:
            case Cond(s="t"):
                value = True
            case Cond(s="f"):
                value = False
            case _Empty():
                raise ValueError("empty")
            case _:
                raise ValueError("unreachable")
    if value is None:
        raise ValueError("no value")
    return value


def get_value(ctxt: FlaCtxt) -> int:
    value = None
    for (_, elt) in ctxt.frames[0]:
        match elt:
            case Cond(s=s):
                value = int(s)
            case _Empty():
                raise ValueError("empty")
    if value is None:
        raise ValueError("no value")
    return value


def is_default(ctxt: FlaCtxt) -> bool:
    result = False
    for (_, elt) in ctxt.frames[0]:
        match elt:
            case Cond(s=s):
                result = s.endswith("default")
            case _:
                result = False
    return result


def pop_back(frames: tuple) -> tuple:
    if not frames:
        return ()
    return frames[:-1]


def push_back(frame: dict, ctxt: FlaCtxt) -> FlaCtxt:
    if size == 0:
        return FlaCtxt(())
    new_frame = _frame_of(frame)
    frames = ctxt.frames
    if len(frames) == size:
        return FlaCtxt((new_frame,) + pop_back(frames))
    return FlaCtxt((new_frame,) + frames)


def cartesian(l1: list, l2: list) -> list:
    return [(x, y) for x in l1 for y in l2]


def apply(bb: Basicblock, next_bb_list: list, ctxt: FlaCtxt, mem) -> list:
    """Derive successor (basicblock, context) pairs.

    For a `Switch` terminator the new context records `bb_name -> Cond(case)` for
    the matched successor; for everything else the context is unchanged. (The
    OCaml's value-based case filter and the `CondBr` arm are commented out; the
    dead `Env.find`/`AbsMemory.find` lines in the Switch arm have no effect and
    are omitted here — see docs/port-notes.md.)
    """
    term = bb.term
    match term:
        case term_mod.Switch(default_succ=default_succ, succ=succ):
            succ_lst = []
            for (case, s) in succ:
                if isinstance(case, ConstInt):
                    z_case = str(case.value)
                    succ_lst.append((z_case, expr_mod.typed_var_of_expr(s).name))
                else:
                    raise ValueError("apply error1")
            succ_lst = [("default", expr_mod.typed_var_of_expr(default_succ).name)] + succ_lst

            result = []
            for nxt in next_bb_list:
                found = next(((c, s) for (c, s) in succ_lst if s == nxt.bb_name), None)
                if found is not None:
                    case, _ = found
                    new_ctxt = push_back({bb.bb_name: Cond(case)}, ctxt)
                    result.append((nxt, new_ctxt))
            return result
        case _:
            return [(nb, ctxt) for nb in next_bb_list]
