from __future__ import annotations

from verifier.ast import (
    Cmd, Formula, Expr,
    Skip, Assign, Seq, If, While, Assert, Assume,
    Not, And, Or, Implies, Forall, Exists,
    Var, Const, BinOp, UnaryOp
)

def _free_vars(node) -> set[str]:
    """Множество свободных переменных в выражении/формуле."""
    if isinstance(node, Var):
        return {node.name}
    if isinstance(node, Const):
        return set()
    if isinstance(node, UnaryOp):
        return _free_vars(node.expr)
    if isinstance(node, BinOp):
        return _free_vars(node.left) | _free_vars(node.right)
    if isinstance(node, Not):
        return _free_vars(node.formula)
    if isinstance(node, (And, Or, Implies)):
        return _free_vars(node.left) | _free_vars(node.right)
    if isinstance(node, Forall):
        return _free_vars(node.body) - {node.var}
    if isinstance(node, Exists):
        return _free_vars(node.body) - {node.var}
    raise TypeError(f"_free_vars: неожиданный узел {type(node).__name__}")


def _fresh_name(base: str, forbidden: set[str]) -> str:
    """Свежее имя, не встречающееся в forbidden."""
    i = 0
    while f"{base}__{i}" in forbidden:
        i += 1
    return f"{base}__{i}"

def substitute(formula: Formula, var: str, expr: Expr) -> Formula:
    """
    Подстановка expr вместо var в формуле.
    Должна корректно обрабатывать захват связанных переменных
    (Forall / Exists).
    """
    # Атомарные
    if isinstance(formula, Var):
        return expr if formula.name == var else formula
    if isinstance(formula, Const):
        return formula

    # Expr-узлы (могут встречаться внутри формул)
    if isinstance(formula, UnaryOp):
        return UnaryOp(formula.op, substitute(formula.expr, var, expr))
    if isinstance(formula, BinOp):
        return BinOp(
            formula.op,
            substitute(formula.left, var, expr),
            substitute(formula.right, var, expr),
        )

    # Логические связки
    if isinstance(formula, Not):
        return Not(substitute(formula.formula, var, expr))
    if isinstance(formula, And):
        return And(
            substitute(formula.left, var, expr),
            substitute(formula.right, var, expr),
        )
    if isinstance(formula, Or):
        return Or(
            substitute(formula.left, var, expr),
            substitute(formula.right, var, expr),
        )
    if isinstance(formula, Implies):
        return Implies(
            substitute(formula.left, var, expr),
            substitute(formula.right, var, expr),
        )

    # Кванторы — здесь и происходит борьба с захватом
    if isinstance(formula, Forall):
        if formula.var == var:
            return formula  # связанная переменная затеняет var
        if formula.var not in _free_vars(expr):
            return Forall(formula.var, substitute(formula.body, var, expr))
        # Иначе — переименовываем связанную переменную
        forbidden = _free_vars(formula.body) | _free_vars(expr) | {var}
        fresh = _fresh_name(formula.var, forbidden)
        renamed = substitute(formula.body, formula.var, Var(fresh))
        return Forall(fresh, substitute(renamed, var, expr))

    if isinstance(formula, Exists):
        if formula.var == var:
            return formula
        if formula.var not in _free_vars(expr):
            return Exists(formula.var, substitute(formula.body, var, expr))
        forbidden = _free_vars(formula.body) | _free_vars(expr) | {var}
        fresh = _fresh_name(formula.var, forbidden)
        renamed = substitute(formula.body, formula.var, Var(fresh))
        return Exists(fresh, substitute(renamed, var, expr))

    raise TypeError(f"substitute: неожиданный узел {type(formula).__name__}")


def wp(command: Cmd, post: Formula) -> Formula:
    """
    Вычисляет weakest precondition команды относительно постусловия.
    Правила:
    - wp(skip, Q)                    = Q
    - wp(x := e, Q)                  = Q[e/x]
    - wp(c1; c2, Q)                  = wp(c1, wp(c2, Q))
    - wp(if b then c1 else c2, Q)    = (b -> wp(c1, Q)) ∧ (¬b -> wp(c2, Q))
    - wp(while b do {I} c, Q)        = I          (приближённый wp)
    - wp(assert P, Q)                = P ∧ Q
    - wp(assume P, Q)                = P -> Q
    """
    if isinstance(command, Skip):
        return post
    
    if isinstance(command, Assign):
        return substitute(post, command.var, command.expr)
    
    if isinstance(command, Seq):
        return wp(command.first, wp(command.second, post))
    
    if isinstance(command, If):
        return And(
            Implies(command.cond, wp(command.then_branch, post)),
            Implies(Not(command.cond), wp(command.else_branch, post)),
        )

    if isinstance(command, While):
        return command.invariant

    if isinstance(command, Assert):
        return And(command.formula, post)

    if isinstance(command, Assume):
        return Implies(command.formula, post)

    raise TypeError(f"wp: неожиданная команда {type(command).__name__}")