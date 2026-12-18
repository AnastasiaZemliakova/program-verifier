import pytest
from verifier.ast.nodes import (
    Var, Const, BinOp, UnaryOp, Not, And, Or, Implies,
    Skip, Assign, Seq, If, While, Program, Forall, Exists
)
from verifier.vc.generator import generate_vcs
from verifier.vc.normalizer import normalize


# --- Вспомогательные функции для создания узлов ---
def var(name): return Var(name)


class TestNormalize:
    """Тесты для нормализатора формул (упрощение перед отправкой в Z3)."""

    def test_double_negation(self):
        # ¬(¬P) -> P
        formula = Not(Not(var("x")))
        assert normalize(formula) == var("x")

    def test_boolean_constants_and(self):
        # True ∧ P -> P
        assert normalize(And(Const(True), var("x"))) == var("x")
        # False ∧ P -> False
        assert normalize(And(Const(False), var("x"))) == Const(False)

    def test_boolean_constants_or(self):
        # False ∨ P -> P
        assert normalize(Or(Const(False), var("x"))) == var("x")
        # True ∨ P -> True
        assert normalize(Or(Const(True), var("x"))) == Const(True)

    def test_implication_with_false_left(self):
        # False -> P не изменяется
        assert normalize(Implies(Const(False), var("x"))) == Implies(Const(False), var("x"))

    def test_nested_normalization(self):
        # Проверяем рекурсивный обход: ¬(¬(x > 0)) должно стать x > 0
        inner = BinOp(">", var("x"), Const(0))
        formula = Not(Not(inner))
        assert normalize(formula) == inner

    def test_negate_forall(self):
        # ¬(∀x P) → ∃x ¬P
        formula = Not(Forall("x", var("P")))
        result = normalize(formula)

        assert isinstance(result, Exists)
        assert result.var == "x"
        assert isinstance(result.body, Not)
        assert result.body.formula == var("P")

    def test_negate_exists(self):
        # ¬(∃y Q) → ∀y ¬Q
        formula = Not(Exists("y", var("Q")))
        result = normalize(formula)

        assert isinstance(result, Forall)
        assert result.var == "y"
        assert isinstance(result.body, Not)
        assert result.body.formula == var("Q")

    def test_pull_quantifier_from_and_left(self):
        # (∀x P(x)) ∧ Q  →  ∀x (P(x) ∧ Q), если x не свободна в Q
        left = Forall("x", BinOp("=", var("x"), Const(0)))
        right = var("y")  # y ≠ x
        formula = And(left, right)
        result = normalize(formula)

        assert isinstance(result, Forall)
        assert result.var == "x"
        assert isinstance(result.body, And)

    def test_pull_quantifier_alpha_conversion(self):
        # (∀x P(x)) ∧ Q(x)  →  ∀z (P(z) ∧ Q(x)), т.к. x свободна в правой части
        left = Forall("x", BinOp("=", var("x"), Const(0)))
        right = var("x")  # x СВОБОДНА справа!
        formula = And(left, right)
        result = normalize(formula)

        # Должна произойти alpha-конверсия: x -> x0 (или другое свежее имя)
        assert isinstance(result, Forall)
        assert result.var != "x", "Переименование связанной переменной не произошло!"
        assert isinstance(result.body, And)

    def test_nested_quantifier_normalization(self):
        # Проверка рекурсии: ¬(∀x ∃y P) → ∃x ∀y ¬P
        inner = Exists("y", var("P"))
        formula = Not(Forall("x", inner))
        result = normalize(formula)

        assert isinstance(result, Exists)
        assert result.var == "x"
        assert isinstance(result.body, Forall)
        assert result.body.var == "y"
        assert isinstance(result.body.body, Not)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])