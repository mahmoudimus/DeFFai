import llvmlite.binding as llvm

from deffai.rebuild.origfn import read_function, classify_operand, OrigFn, OrigInstr


SWITCH_LL = """
define i32 @f(i32 %a) {
entry:
  %p = alloca i32
  store i32 %a, ptr %p
  %sv = load i32, ptr %p
  switch i32 %sv, label %def [ i32 1, label %one ]
one:
  ret i32 1
def:
  ret i32 0
}
"""


def _read():
    mod = llvm.parse_assembly(SWITCH_LL)
    return read_function(mod.get_function("f"))


def test_blocks_by_loc():
    fn = _read()
    assert isinstance(fn, OrigFn)
    assert set(fn.blocks_by_loc) == {"entry", "one", "def"}


def test_entry_terminator_is_switch():
    fn = _read()
    assert fn.blocks_by_loc["entry"].terminator.opcode == "switch"
    # all instructions, terminator included
    assert fn.blocks_by_loc["entry"].instrs[-1].opcode == "switch"
    assert [i.opcode for i in fn.blocks_by_loc["entry"].instrs] == [
        "alloca", "store", "load", "switch",
    ]


def test_def_by_name_resolves_load():
    fn = _read()
    # keys are text-parsed SSA names (with '%'), so numbered -O0 values work too
    assert fn.def_by_name["%sv"].opcode == "load"
    assert fn.def_by_name["%p"].opcode == "alloca"
    # store has no result name -> not indexed
    assert "" not in fn.def_by_name


def test_ids_are_unique_and_running():
    fn = _read()
    ids = [i.id for b in fn.blocks_by_loc.values() for i in b.instrs]
    assert ids == sorted(ids)
    assert len(ids) == len(set(ids))


def test_signature():
    fn = _read()
    assert fn.name == "f"
    assert str(fn.return_type) == "i32"
    assert len(fn.args) == 1


def test_classify_switch_cond_is_instr():
    fn = _read()
    switch = fn.blocks_by_loc["entry"].terminator
    # switch operands = [cond, default_block, val1, dest1, ...]
    assert classify_operand(switch.operands[0]) == ("instr", "%sv")


def test_classify_block_operand():
    fn = _read()
    switch = fn.blocks_by_loc["entry"].terminator
    kind, key = classify_operand(switch.operands[1])  # default label
    assert kind == "block"
    assert key == "def"


def test_classify_const_operand():
    fn = _read()
    switch = fn.blocks_by_loc["entry"].terminator
    # operand[2] is the i32 1 case value -> a constant
    kind, payload = classify_operand(switch.operands[2])
    assert kind == "const"
    assert payload is switch.operands[2]


def test_classify_arg_operand():
    fn = _read()
    store = fn.blocks_by_loc["entry"].instrs[1]
    assert store.opcode == "store"
    # store operands = [value, ptr]; value is the argument %a (text-parsed key)
    assert classify_operand(store.operands[0]) == ("arg", "i32%a")
