import pytest

from verifier.ast import (
    And, Assert, Assign, Assume, BinOp, Const, Exists, Forall, If, Implies,
    Not, Seq, Skip, Var, While,
)
from verifier.wp import substitute, wp


X = Var("x")
Y = Var("y")
P = Var("p")
Q = Var("q")
FALSE = Const(False)
TRUE = Const(True)
POST = BinOp("=", X, Const(2))


@pytest.mark.parametrize(
    ("command", "post", "expected"),
    [
        pytest.param(Skip(), Q, Q, id="skip"),
        pytest.param(Assign("x", Y), POST, BinOp("=", Y, Const(2)), id="assign"),
        pytest.param(
            Seq(Assign("x", Const(1)), Assign("x", BinOp("+", X, Const(1)))),
            POST,
            BinOp("=", BinOp("+", Const(1), Const(1)), Const(2)),
            id="sequence-substitutes-backwards",
        ),
        pytest.param(
            If(P, Assign("x", Const(2)), Assign("x", Const(0))),
            POST,
            And(
                Implies(P, BinOp("=", Const(2), Const(2))),
                Implies(Not(P), BinOp("=", Const(0), Const(2))),
            ),
            id="conditional-checks-both-branches",
        ),
        pytest.param(Assert(P), Q, And(P, Q), id="assert"),
        pytest.param(Assume(FALSE), FALSE, Implies(FALSE, FALSE), id="assume-false"),
        pytest.param(While(P, Q, Skip()), FALSE, Q, id="loop-returns-invariant"),
    ],
)
def test_wp_rules(command, post, expected):
    assert wp(command, post) == expected


@pytest.mark.parametrize("quantifier", [Forall, Exists])
def test_substitution_preserves_shadowed_variable(quantifier):
    formula = quantifier("x", BinOp("=", X, Y))

    assert substitute(formula, "x", Const(3)) == formula


@pytest.mark.parametrize("quantifier", [Forall, Exists])
def test_substitution_avoids_variable_capture(quantifier):
    formula = quantifier("y", BinOp("=", X, Y))

    result = substitute(formula, "x", Y)

    assert isinstance(result, quantifier)
    assert result.var != "y"
    assert result.body == BinOp("=", Y, Var(result.var))


def test_substitution_preserves_free_variable_with_candidate_fresh_name():
    free = Var("y__0")
    formula = Forall("y", BinOp("=", BinOp("+", X, Y), free))

    result = substitute(formula, "x", Y)

    assert result.var not in {"y", free.name}
    assert result.body == BinOp("=", BinOp("+", Y, Var(result.var)), free)


def test_assignment_substitution_respects_scope_in_compound_postcondition():
    quantified = Forall("x", BinOp("=", X, X))
    postcondition = And(quantified, Not(BinOp("=", X, Const(0))))

    result = wp(Assign("x", Y), postcondition)

    assert result == And(quantified, Not(BinOp("=", Y, Const(0))))