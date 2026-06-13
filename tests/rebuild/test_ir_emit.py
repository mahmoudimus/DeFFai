"""Tests for deffai.rebuild.ir_emit (P2.2)."""
import llvmlite.binding as llvm
import llvmlite.ir as ir

from deffai.rebuild import origfn
from deffai.rebuild.ir_emit import to_ir_type, const_of, emit_instr


# A tiny original function exercising add, zext, icmp slt.
ORIG_LL = """
define i32 @orig(i32 %a, i1 %c) {
entry:
  %x = add i32 %a, 5
  %y = zext i1 %c to i32
  %z = icmp slt i32 %x, 10
  ret i32 %x
}
"""


def _read_orig():
    mod = llvm.parse_assembly(ORIG_LL)
    mod.verify()
    fn_ref = next(f for f in mod.functions if f.name == "orig")
    return origfn.read_function(fn_ref)


def _orig_by_opcode(ofn, opcode):
    block = ofn.blocks_by_loc["entry"]
    return next(i for i in block.instrs if i.opcode == opcode)


def _stub_resolve(op):
    # Resolve an instruction/argument operand to a constant of its own type so
    # casts (e.g. zext i1 -> i32) aren't collapsed into a no-op. Defaults to i32.
    typ = to_ir_type(op.type)
    if not isinstance(typ, ir.IntType):
        typ = ir.IntType(32)
    return ir.Constant(typ, 1)


def test_to_ir_type():
    ofn = _read_orig()
    add = _orig_by_opcode(ofn, "add")
    t = to_ir_type(add.type)
    assert isinstance(t, ir.IntType) and t.width == 32

    cmp_ = _orig_by_opcode(ofn, "icmp")
    tb = to_ir_type(cmp_.type)
    assert isinstance(tb, ir.IntType) and tb.width == 1


def test_const_of_parses_int_and_bool():
    ofn = _read_orig()
    add = _orig_by_opcode(ofn, "add")
    # second operand of `add i32 %a, 5` is the constant 5
    c = const_of(add.operands[1])
    assert isinstance(c, ir.Constant)
    assert c.type == ir.IntType(32)
    assert c.constant == 5


def _fresh_builder():
    module = ir.Module(name="m")
    fnty = ir.FunctionType(ir.VoidType(), [ir.IntType(32)])
    func = ir.Function(module, fnty, name="g")
    block = func.append_basic_block(name="entry")
    builder = ir.IRBuilder(block)
    return module, builder


def test_emit_add_zext_icmp_text():
    ofn = _read_orig()
    module, builder = _fresh_builder()

    add = _orig_by_opcode(ofn, "add")
    zext = _orig_by_opcode(ofn, "zext")
    icmp = _orig_by_opcode(ofn, "icmp")

    v_add = emit_instr(builder, add, _stub_resolve)
    v_zext = emit_instr(builder, zext, _stub_resolve)
    v_icmp = emit_instr(builder, icmp, _stub_resolve)
    builder.ret_void()

    assert isinstance(v_add, ir.Value)
    assert isinstance(v_zext, ir.Value)
    assert isinstance(v_icmp, ir.Value)

    text = str(module)
    assert "add" in text
    assert "zext" in text
    # llvmlite prints signed-less-than as "icmp slt"
    assert "icmp slt" in text


def test_emitted_module_verifies():
    """Build a self-contained valid function and confirm it parses + verifies."""
    ofn = _read_orig()

    module = ir.Module(name="m")
    # void g(i32 %a, i1 %c) — matches the original's argument types so the
    # stub resolve (i32 7) and emitted ops are consistent.
    fnty = ir.FunctionType(ir.VoidType(), [ir.IntType(32), ir.IntType(1)])
    func = ir.Function(module, fnty, name="g")
    block = func.append_basic_block(name="entry")
    builder = ir.IRBuilder(block)

    add = _orig_by_opcode(ofn, "add")
    zext = _orig_by_opcode(ofn, "zext")
    icmp = _orig_by_opcode(ofn, "icmp")

    emit_instr(builder, add, _stub_resolve)
    emit_instr(builder, zext, _stub_resolve)
    emit_instr(builder, icmp, _stub_resolve)
    builder.ret_void()

    parsed = llvm.parse_assembly(str(module))
    parsed.verify()  # raises on failure
