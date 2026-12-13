from verifier.ast.nodes import (Var, Const, BinOp, UnaryOp, Not, And,
                                Or, Implies, Forall, Exists)
from verifier.wp.wp import free_vars


def _pull_quantifier(operator, left, right):
    """
    Пытается вынести квантор из левой или правой части
    логической связки.

    Вынос разрешён, если переменная квантора
    не является свободной в другой части.
    """

    # Вынос из левой части
    if isinstance(left, (Forall, Exists)):
        if left.var not in free_vars(right):
            return type(left)(
                left.var,
                operator(left.body, right)
            )

    # Вынос из правой части
    if isinstance(right, (Forall, Exists)):
        if right.var not in free_vars(left):
            return type(right)(
                right.var,
                operator(left, right.body)
            )

    return None


def normalize(formula):
    """Рекурсивная нормализация формулы."""

    # Переменные и константы
    if isinstance(formula, (Var, Const)):
        return formula

    # Бинарное выражение
    if isinstance(formula, BinOp):
        return BinOp(
            formula.op,
            normalize(formula.left),
            normalize(formula.right)
        )

    # Унарное выражение
    if isinstance(formula, UnaryOp):
        expr = normalize(formula.expr)

        if formula.op == "¬":
            if isinstance(expr, Const) and isinstance(expr.value, bool):
                return Const(not expr.value)

            if isinstance(expr, UnaryOp) and expr.op == "¬":
                return normalize(expr.expr)

        return UnaryOp(formula.op, expr)

    # Отрицание
    if isinstance(formula, Not):
        inner = normalize(formula.formula)

        # ¬(¬P) -> P
        if isinstance(inner, Not):
            return normalize(inner.formula)

        # ¬True -> False
        # ¬False -> True
        if isinstance(inner, Const) and isinstance(inner.value, bool):
            return Const(not inner.value)

        # ¬(∀x P) -> ∃x ¬P
        if isinstance(inner, Forall):
            return normalize(
                Exists(
                    inner.var,
                    Not(inner.body)
                )
            )

        # ¬(∃x P) -> ∀x ¬P
        if isinstance(inner, Exists):
            return normalize(
                Forall(
                    inner.var,
                    Not(inner.body)
                )
            )

        return Not(inner)

    # Конъюнкция
    if isinstance(formula, And):
        left = normalize(formula.left)
        right = normalize(formula.right)

        # Булевы упрощения
        if isinstance(left, Const) and isinstance(left.value, bool):
            return right if left.value else Const(False)

        if isinstance(right, Const) and isinstance(right.value, bool):
            return left if right.value else Const(False)

        # Вынос кванторов
        result = _pull_quantifier(And, left, right)

        if result is not None:
            return normalize(result)

        return And(left, right)

    # Дизъюнкция
    if isinstance(formula, Or):
        left = normalize(formula.left)
        right = normalize(formula.right)

        # Булевы упрощения
        if isinstance(left, Const) and isinstance(left.value, bool):
            return Const(True) if left.value else right

        if isinstance(right, Const) and isinstance(right.value, bool):
            return Const(True) if right.value else left

        # Вынос кванторов
        result = _pull_quantifier(Or, left, right)

        if result is not None:
            return normalize(result)

        return Or(left, right)

    # Импликация
    if isinstance(formula, Implies):
        left = normalize(formula.left)
        right = normalize(formula.right)

        if isinstance(left, Const) and isinstance(left.value, bool):
            return right if left.value else Const(True)

        if isinstance(right, Const) and isinstance(right.value, bool):
            return Const(True) if right.value else normalize(Not(left))

        # Левая часть:
        # (forall x P) -> Q = exists x (P -> Q)
        # (exists x P) -> Q = forall x (P -> Q)

        if isinstance(left, Forall):
            if left.var not in free_vars(right):
                return normalize(
                    Exists(
                        left.var,
                        Implies(left.body, right)
                    )
                )

        if isinstance(left, Exists):
            if left.var not in free_vars(right):
                return normalize(
                    Forall(
                        left.var,
                        Implies(left.body, right)
                    )
                )

        # Правая часть:
        # P -> forall x Q = forall x (P -> Q)
        # P -> exists x Q = exists x (P -> Q)

        result = _pull_quantifier(Implies, left, right)

        if result is not None:
            return normalize(result)

        return Implies(left, right)

    # Квантор всеобщности
    if isinstance(formula, Forall):
        return Forall(
            formula.var,
            normalize(formula.body)
        )

    # Квантор существования
    if isinstance(formula, Exists):
        return Exists(
            formula.var,
            normalize(formula.body)
        )

    raise TypeError(
        f"normalize: неизвестный узел {type(formula).__name__}"
    )
