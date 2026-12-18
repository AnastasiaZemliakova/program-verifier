from verifier.ast import And, Assign, BinOp, Const, Implies, Not, Program, Seq, Var, While
from verifier.vc import generate_vcs


def test_assignment_generates_main_condition_with_substitution():
    x = Var("x")
    precondition = BinOp(">=", x, Const(0))
    increment = BinOp("+", x, Const(1))
    program = Program(precondition, BinOp(">", x, Const(0)), Assign("x", increment))

    vcs = generate_vcs(program)

    assert len(vcs) == 1, vcs
    assert vcs[0].formula == Implies(precondition, BinOp(">", increment, Const(0)))


def test_loop_generates_entry_preservation_and_exit_conditions():
    x = Var("x")
    initial = BinOp("=", x, Const(0))
    guard = BinOp("<", x, Const(2))
    invariant = BinOp("<=", x, Const(2))
    postcondition = BinOp("=", x, Const(2))
    increment = BinOp("+", x, Const(1))
    program = Program(initial, postcondition, While(guard, invariant, Assign("x", increment)))

    vcs = generate_vcs(program)

    assert len(vcs) == 3, vcs
    assert vcs[0].formula == Implies(initial, invariant)
    assert Implies(And(invariant, Not(guard)), postcondition) in [vc.formula for vc in vcs]
    assert Implies(And(invariant, guard), BinOp("<=", increment, Const(2))) in [
        vc.formula for vc in vcs
    ]


def test_loop_exit_uses_postcondition_of_following_command():
    x = Var("x")
    y = Var("y")
    guard = BinOp("<", x, Const(2))
    invariant = BinOp("<=", x, Const(2))
    loop = While(guard, invariant, Assign("x", BinOp("+", x, Const(1))))
    program = Program(
        Const(True),
        BinOp("=", y, Const(2)),
        Seq(loop, Assign("y", x)),
    )

    vcs = generate_vcs(program)

    expected_exit = Implies(And(invariant, Not(guard)), BinOp("=", x, Const(2)))
    assert expected_exit in [vc.formula for vc in vcs]
