from fractions import Fraction

import pytest

from verifier.ast import And, BinOp, Const, Forall, Implies, Var
from verifier.vc import VC


P = Var("p")
X = Var("x")


@pytest.mark.parametrize(
    ("formula", "expected"),
    [
        pytest.param(Implies(P, P), "proved", id="boolean-variable"),
        pytest.param(BinOp("=", P, Const(True)), "failed", id="boolean-equality"),
        pytest.param(BinOp("<", X, Const(10)), "failed", id="integer-comparison"),
        pytest.param(And(P, BinOp("<", X, Const(10))), "failed", id="mixed-types"),
        pytest.param(BinOp("!=", Const(5), Const(5)), "failed", id="not-equal"),
        pytest.param(BinOp("=", Const(Fraction(1, 2)), Const(0.5)), "proved", id="fraction"),
        pytest.param(
            Forall("x", BinOp(">", BinOp("+", X, Const(1)), X)),
            "proved",
            id="universal-quantifier",
        ),
        pytest.param(
            BinOp("=", BinOp("/", Const(6), Const(2)), Const(3)),
            "proved",
            id="integer-division",
        ),
    ],
)
def test_z3_verdict(z3_solver, assert_verdict, formula, expected):
    vc = VC("formula", formula)

    verdict = z3_solver.solve([vc])

    assert_verdict(verdict, expected, solver="Z3Solver", vcs=[vc])
    if expected == "failed":
        assert verdict.failed_vcs == [vc], verdict
        assert isinstance(verdict.model, dict), verdict


def test_z3_returns_counterexample_that_violates_postcondition(z3_solver, assert_verdict):
    precondition = BinOp(">=", X, Const(0))
    postcondition = BinOp(">", X, Const(0))
    vc = VC("requires_does_not_imply_ensures", Implies(precondition, postcondition), "program")

    verdict = z3_solver.solve([vc])

    assert_verdict(verdict, "failed", solver="Z3Solver", vcs=[vc])
    assert verdict.model == {"x": 0}, verdict
    assert verdict.failed_vcs == [vc], verdict
