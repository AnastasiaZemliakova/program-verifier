from __future__ import annotations
from verifier.ast.nodes import (
    Var, Const, BinOp, UnaryOp, Not,
    And, Or, Implies, Forall, Exists
)
from verifier.wp.wp import free_vars, fresh_name


def normalize(formula):
    """Рекурсивная нормализация."""
    # Атомы
    if isinstance(formula, (Var, Const)):
        return formula

    # Бинарные выражения
    if isinstance(formula, BinOp):
        return BinOp(
            formula.op,
            normalize(formula.left),
            normalize(formula.right),
        )

    # Унарные выражения (арифметический минус и т.п.)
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
        # ¬(¬P) → P
        if isinstance(inner, Not):
            return normalize(inner.formula)
        # ¬True → False, ¬False → True
        if isinstance(inner, Const) and isinstance(inner.value, bool):
            return Const(not inner.value)
        # ¬(∀x P) → ∃x ¬P
        if isinstance(inner, Forall):
            return normalize(Exists(inner.var, Not(inner.body)))
        # ¬(∃x P) → ∀x ¬P
        if isinstance(inner, Exists):
            return normalize(Forall(inner.var, Not(inner.body)))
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
        # Вынос кванторов
        result = _pull_quantifier(Implies, left, right)
        if result is not None:
            return normalize(result)
        return Implies(left, right)

    # Кванторы
    if isinstance(formula, Forall):
        return Forall(formula.var, normalize(formula.body))
    if isinstance(formula, Exists):
        return Exists(formula.var, normalize(formula.body))

    raise TypeError(f"normalize: неизвестный узел {type(formula).__name__}")


def _rename_bound_var(formula, old_var: str, new_var: str):
    """
    Замена связанной переменной old_var на new_var внутри тела квантора.
    Корректно останавливается при shadowing (вложенный квантор по той же переменной).
    """
    if isinstance(formula, Var):
        return Var(new_var) if formula.name == old_var else formula
    if isinstance(formula, Const):
        return formula
    if isinstance(formula, UnaryOp):
        return UnaryOp(formula.op, _rename_bound_var(formula.expr, old_var, new_var))
    if isinstance(formula, BinOp):
        return BinOp(
            formula.op,
            _rename_bound_var(formula.left, old_var, new_var),
            _rename_bound_var(formula.right, old_var, new_var),
        )
    if isinstance(formula, Not):
        return Not(_rename_bound_var(formula.formula, old_var, new_var))
    if isinstance(formula, (And, Or, Implies)):
        cls = type(formula)
        return cls(
            _rename_bound_var(formula.left, old_var, new_var),
            _rename_bound_var(formula.right, old_var, new_var),
        )
    if isinstance(formula, (Forall, Exists)):
        # Shadowing: вложенный квантор по той же переменной скрывает внешнюю
        if formula.var == old_var:
            return formula
        cls = type(formula)
        return cls(
            formula.var,
            _rename_bound_var(formula.body, old_var, new_var),
        )
    raise TypeError(f"_rename_bound_var: неизвестный узел {type(formula).__name__}")


def _pull_quantifier(operator, left, right):
    """
    Выносит квантор из левой или правой части логической связки.
    При конфликте имён выполняет alpha-conversion, учитывая и свободные,
    и связанные переменные во всей формуле.
    """
    # --- Вынос из ЛЕВОЙ части ---
    if isinstance(left, (Forall, Exists)):
        q_var = left.var
        other_fv = free_vars(right)

        # Собираем все запрещённые имена: свободные в другой части + все связанные в теле
        all_bound_in_body = _bound_vars(left.body)
        all_bound_in_other = _bound_vars(right)

        if q_var in other_fv or q_var in all_bound_in_other:
            # Если имя конфликтует, ищем новое
            forbidden = free_vars(left.body) | other_fv | all_bound_in_body | all_bound_in_other | {q_var}
            fresh = fresh_name(q_var, forbidden)
            new_body = _rename_bound_var(left.body, q_var, fresh)
            target_var = fresh
        else:
            new_body = left.body
            target_var = q_var

        # Для импликации: (Qx.P) -> R  ≡  Q'x.(P -> R)
        if operator is Implies:
            new_quant = Exists if isinstance(left, Forall) else Forall
            return new_quant(target_var, Implies(new_body, right))

        # Для And/Or тип квантора сохраняется
        return type(left)(target_var, operator(new_body, right))

    # --- Вынос из ПРАВОЙ части ---
    if isinstance(right, (Forall, Exists)):
        q_var = right.var
        other_fv = free_vars(left)

        all_bound_in_body = _bound_vars(right.body)
        all_bound_in_other = _bound_vars(left)

        if q_var in other_fv or q_var in all_bound_in_other:
            forbidden = free_vars(right.body) | other_fv | all_bound_in_body | all_bound_in_other | {q_var}
            fresh = fresh_name(q_var, forbidden)
            new_body = _rename_bound_var(right.body, q_var, fresh)
            target_var = fresh
        else:
            new_body = right.body
            target_var = q_var

        # Справа тип квантора никогда не меняется
        return type(right)(target_var, operator(left, new_body))

    return None


def _bound_vars(formula) -> set[str]:
    """Возвращает множество всех связанных переменных в формуле."""
    if isinstance(formula, (Var, Const)):
        return set()
    if isinstance(formula, UnaryOp):
        return _bound_vars(formula.expr)
    if isinstance(formula, BinOp):
        return _bound_vars(formula.left) | _bound_vars(formula.right)
    if isinstance(formula, Not):
        return _bound_vars(formula.formula)
    if isinstance(formula, (And, Or, Implies)):
        return _bound_vars(formula.left) | _bound_vars(formula.right)
    if isinstance(formula, Forall):
        return {formula.var} | _bound_vars(formula.body)
    if isinstance(formula, Exists):
        return {formula.var} | _bound_vars(formula.body)
    return set()