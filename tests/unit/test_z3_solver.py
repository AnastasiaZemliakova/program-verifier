import pytest

from verifier.ast import (
    Var,
    Const,
    BinOp,
    Not,
    Implies,
)
from verifier.vc import VC
from verifier.solver import Z3Solver


def test_boolean_variable():
    solver = Z3Solver()

    vc = VC("boolean_test", Var("p"))
    result = solver.solve([vc])

    # p может быть False, поэтому утверждение не доказано
    assert result.status == "failed"
    assert result.model["p"] is False


def test_boolean_implication():
    solver = Z3Solver()

    vc = VC(
        "implication_test",
        Implies(Var("p"), Var("p"))
    )
    result = solver.solve([vc])

    assert result.status == "proved"


def test_integer_variable():
    solver = Z3Solver()

    vc = VC(
        "integer_test",
        BinOp(">", Var("x"), Const(0))
    )
    result = solver.solve([vc])

    # x может быть равен 0 или меньше 0
    assert result.status == "failed"
    assert "x" in result.model


def test_boolean_equality():
    solver = Z3Solver()

    vc = VC(
        "boolean_equality_test",
        BinOp("=", Var("p"), Const(True))
    )
    result = solver.solve([vc])

    assert result.status == "failed"
    assert result.model["p"] is False


def test_incompatible_variable_types():
    solver = Z3Solver()

    # p сначала используется как Bool,
    # затем как Int в арифметическом сравнении
    formula = Implies(
        Var("p"),
        BinOp(">", Var("p"), Const(0))
    )

    vc = VC("type_conflict_test", formula)

    with pytest.raises(TypeError):
        solver.solve([vc])