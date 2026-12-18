import pytest

from verifier.ast import (
    Assert, Assign, Assume, BinOp, Const, If, Program, Seq, Skip, Var, While,
)


TRUE = Const(True)
FALSE = Const(False)
X = Var("x")
Y = Var("y")
ZERO = Const(0)
ONE = Const(1)
TWO = Const(2)
X_IS_ZERO = BinOp("=", X, ZERO)
X_IS_TWO = BinOp("=", X, TWO)
X_NONNEGATIVE = BinOp(">=", X, ZERO)
COUNT_TO_TWO = While(
    BinOp("<", X, TWO),
    BinOp("<=", X, TWO),
    Assign("x", BinOp("+", X, ONE)),
)


def nested_loop(inner_update):
    inner = While(BinOp("<", Y, ONE), BinOp("<=", Y, ONE), inner_update)
    return While(
        BinOp("<", X, ONE),
        BinOp("<=", X, ONE),
        Seq(Assign("y", ZERO), Seq(inner, Assign("x", ONE))),
    )


@pytest.mark.parametrize(
    ("program", "expected"),
    [
        pytest.param(Program(TRUE, X_IS_TWO, Assign("x", TWO)), "proved", id="assignment"),
        pytest.param(
            Program(TRUE, X_IS_TWO, Assign("x", ONE)), "failed", id="wrong-assignment",
        ),
        pytest.param(
            Program(TRUE, X_IS_TWO, Seq(Assign("x", ONE), Assign("x", TWO))),
            "proved",
            id="assignment-order",
        ),
        pytest.param(
            Program(TRUE, X_IS_TWO, Seq(Assign("x", TWO), Assign("x", ONE))),
            "failed",
            id="reversed-assignment-order",
        ),
        pytest.param(
            Program(TRUE, X_NONNEGATIVE, If(X_IS_ZERO, Assign("x", ONE), Assign("x", ZERO))),
            "proved",
            id="both-branches-correct",
        ),
        pytest.param(
            Program(TRUE, X_IS_TWO, If(X_IS_ZERO, Assign("x", TWO), Assign("x", ONE))),
            "failed",
            id="else-branch-violates-postcondition",
        ),
        pytest.param(
            Program(TRUE, X_IS_TWO, If(X_IS_ZERO, Assign("x", ONE), Assign("x", TWO))),
            "failed",
            id="then-branch-violates-postcondition",
        ),
        pytest.param(Program(TRUE, TRUE, Assert(FALSE)), "failed", id="assert-false"),
        pytest.param(
            Program(TRUE, TRUE, Seq(Assign("x", ZERO), Assert(X_IS_ZERO))),
            "proved",
            id="assert-after-assignment",
        ),
        pytest.param(
            Program(TRUE, FALSE, Seq(Assume(FALSE), Assert(FALSE))),
            "proved",
            id="assume-false-makes-assertion-and-postcondition-unreachable",
        ),
        pytest.param(
            Program(TRUE, TRUE, Seq(Assert(FALSE), Assume(FALSE))),
            "failed",
            id="assume-false-does-not-hide-earlier-assert",
        ),
        pytest.param(
            Program(X_IS_ZERO, X_IS_ZERO, While(FALSE, X_IS_ZERO, Skip())),
            "proved",
            id="empty-loop",
        ),
        pytest.param(
            Program(TRUE, FALSE, While(TRUE, TRUE, Skip())),
            "proved",
            id="nonterminating-empty-loop-partial-correctness",
        ),
        pytest.param(Program(X_IS_ZERO, X_IS_TWO, COUNT_TO_TWO), "proved", id="loop"),
        pytest.param(
            Program(TRUE, X_IS_TWO, COUNT_TO_TWO), "failed", id="loop-invariant-entry",
        ),
        pytest.param(
            Program(
                X_IS_ZERO,
                X_IS_TWO,
                While(BinOp("<", X, TWO), X_NONNEGATIVE, Assign("x", Const(-1))),
            ),
            "failed",
            id="loop-invariant-preservation",
        ),
        pytest.param(
            Program(X_IS_ZERO, X_IS_ZERO, COUNT_TO_TWO), "failed", id="loop-exit",
        ),
        pytest.param(
            Program(X_IS_ZERO, BinOp("=", X, ONE), nested_loop(Assign("y", ONE))),
            "proved",
            id="nested-loops",
        ),
        pytest.param(
            Program(X_IS_ZERO, BinOp("=", X, ONE), nested_loop(Assign("y", TWO))),
            "failed",
            id="inner-loop-invariant-preservation",
        ),
    ],
)
def test_annotated_program_verdict(program, expected, vc_generator, z3_solver, assert_verdict):
    vcs = vc_generator(program)

    assert vcs, "Для программы должно быть сгенерировано хотя бы одно VC"
    verdict = z3_solver.solve(vcs)
    assert_verdict(verdict, expected, solver="Z3Solver", vcs=vcs)
    if expected == "failed":
        assert isinstance(verdict.model, dict), f"Контрпример отсутствует: {verdict!r}"
        assert verdict.failed_vcs, f"Нарушенное условие отсутствует: {verdict!r}"