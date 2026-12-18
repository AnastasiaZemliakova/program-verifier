import pytest
from fractions import Fraction

from verifier.ast import (Var, Const, BinOp, Not, And, Implies, Exists, Forall)
from verifier.vc import VC
from verifier.solver import Z3Solver
from verifier.verdict import Verdict
import z3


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

def test_verdict_supports_unknown_vcs():
    verdict = Verdict(
        status="unknown",
        reason="Solver returned unknown",
        unknown_vcs=[],
    )

    assert verdict.status == "unknown"
    assert verdict.reason == "Solver returned unknown"
    assert verdict.unknown_vcs == []

def test_boolean_variable_equality():
    """Две булевы переменные должны сравниваться как Bool."""
    solver = Z3Solver()
    formula = And(
        Var("p"),
        BinOp("=", Var("p"), Var("q")),
    )
    vc = VC("boolean_variables_equality", formula)
    result = solver.solve([vc])
    assert result.status == "failed"
    assert result.model is not None
    assert "p" in result.model
    assert "q" in result.model

def test_variable_type_conflict_raises_error():
    """Переменная не должна одновременно использоваться как Bool и Int."""
    solver = Z3Solver()
    formula = And(
        Var("x"),
        BinOp("<", Var("x"), Const(10)),
    )
    vc = VC("type_conflict", formula)
    with pytest.raises(TypeError):
        solver.solve([vc])

def test_multiple_boolean_variables():
    """Несколько булевых переменных должны корректно обрабатываться."""
    solver = Z3Solver()
    formula = And(
        Var("p"),
        And(
            Var("q"),
            BinOp("=", Var("p"), Var("q")),
        ),
    )
    vc = VC("multiple_boolean_variables", formula)
    result = solver.solve([vc])
    assert result.status == "failed"
    assert result.model is not None

def test_nested_quantifiers_with_same_name():
    formula = Forall("x",Exists("x",BinOp(">",Var("x"),Const(0),),),)
    z3_solver = Z3Solver()
    translated = z3_solver._translate(
        formula,
        free_vars={},
        bound_vars={},
        expect_bool=True,
    )

    solver = z3.Solver()
    solver.add(z3.Not(translated))

    assert solver.check() == z3.unsat

def test_timeout_is_retried_and_then_returns_unknown(monkeypatch):
    vc = VC(
        name="timeout_test",
        formula=Implies(Var("p"), Var("p")),
    )

    calls = []

    class FakeSolver:
        @staticmethod
        def reason_unknown():
            return "timeout"

    def fake_check_single_vc(self, current_vc, timeout_ms):
        calls.append(timeout_ms)
        return z3.unknown, FakeSolver(), {}, "(check-sat)"

    monkeypatch.setattr(
        Z3Solver,
        "_check_single_vc",
        fake_check_single_vc,
    )

    solver = Z3Solver(
        timeout_ms=100,
        retry_on_timeout=True,
    )

    verdict = solver.solve([vc])

    assert calls == [100, 200]
    assert verdict.status == "unknown"
    assert verdict.unknown_vcs == [vc]
    assert "таймаут" in verdict.reason
    