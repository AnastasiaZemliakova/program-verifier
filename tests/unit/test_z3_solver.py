import pytest
from fractions import Fraction

from verifier.ast import (Var, Const, BinOp, Not, And, Implies)
from verifier.vc import VC
from verifier.solver import Z3Solver


def test_boolean_variable():
    """Булева переменная должна корректно обрабатываться."""
    solver = Z3Solver()

    vc = VC(
        "implication_test",
        Implies(Var("p"), Var("p"))
    )
    result = solver.solve([vc])

    assert result.status == "proved"


def test_boolean_equality():
    """Проверка равенства булевой переменной и True."""
    solver = Z3Solver()

    vc = VC(
        "boolean_equality",
        BinOp("=", Var("p"), Const(True))
    )

    result = solver.solve([vc])
    assert result.status == "failed"


def test_arithmetic_comparison():
    """Проверка арифметических переменных."""
    solver = Z3Solver()

    vc = VC(
        "arithmetic_test",
        BinOp("<", Var("x"), Const(10))
    )
    result = solver.solve([vc])

    assert result.status == "failed"


def test_boolean_and_arithmetic_variables():
    """Булевы и целочисленные переменные в одной формуле."""
    solver = Z3Solver()
    formula = And(Var("p"), BinOp("<", Var("x"), Const(10)) )

    vc = VC("mixed_types", formula)
    result = solver.solve([vc])
    assert result.status == "failed"

def test_not_equal():
    """Проверка оператора !=."""
    solver = Z3Solver()

    vc = VC( "not_equal_test",
        BinOp("!=", Const(5), Const(5))
    )

    result = solver.solve([vc])
    assert result.status == "failed"


def test_fraction_constant():
    """Проверка вещественной константы."""
    solver = Z3Solver()

    vc = VC(
        "fraction_test",
        BinOp("=", Const(Fraction(1, 2)), Const(0.5))
    )

    result = solver.solve([vc])
    assert result.status == "proved"