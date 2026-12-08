from __future__ import annotations

from verifier.ast import (
    Cmd, Formula, Expr,
    Skip, Assign, Seq, If, While, Assert, Assume,
    Not, And, Implies,
    Var, BinOp
)


def substitute(formula: Formula, var: str, expr: Expr) -> Formula:
    """
    Подстановка expr вместо var в формуле.
    Должна корректно обрабатывать захват связанных переменных
    (Forall / Exists).
    """
    raise NotImplementedError("Роль 3 должна реализовать")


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
    raise NotImplementedError("Роль 3 должна реализовать")