from __future__ import annotations

from dataclasses import dataclass
from itertools import count
from typing import List, Optional

from verifier.ast import (
    And, Assert, Assign, Assume, BinOp, Cmd, Const, Formula, If, Implies,
    Not, Or, Program, Seq, Skip, Var, While,
)
from verifier.wp import substitute, wp
from verifier.wp.wp import free_vars
from .normalizer import normalize


@dataclass(frozen=True)
class VC:
    """Одно условие корректности."""
    name: str
    formula: Formula
    location: Optional[str] = None

    def __str__(self) -> str:
        return f"{self.name}: {self.formula}"


def _modified(cmd: Cmd) -> set[str]:
    """Переменные, которые могут измениться при исполнении команды."""
    if isinstance(cmd, Assign):
        return {cmd.var}
    if isinstance(cmd, Seq):
        return _modified(cmd.first) | _modified(cmd.second)
    if isinstance(cmd, If):
        return _modified(cmd.then_branch) | _modified(cmd.else_branch)
    if isinstance(cmd, While):
        return _modified(cmd.body)
    return set()


def generate_vcs(program: Program) -> List[VC]:
    """WP передаёт требования назад, контекст пути — факты о состоянии вперёд."""
    main = Implies(program.requires, wp(program.body, program.ensures))
    vcs = [VC(f"{program.name}_correctness", normalize(main), "program")]
    ids = count()

    def fresh(name: str) -> Var:
        # Знак $ недопустим в идентификаторах исходного языка.
        return Var(f"{name}$old{next(ids)}")

    def emit(kind: str, premise: Formula, goal: Formula, path: str) -> None:
        formula = normalize(Implies(premise, goal))
        vcs.append(VC(f"{kind}_{len(vcs)}", formula, path))

    def visit(cmd: Cmd, pre: Formula, post: Formula, path: str) -> Formula:
        """Возвращает условия пути после команды для следующих проверок."""
        if isinstance(cmd, Skip):
            return pre
        if isinstance(cmd, Assign):
            # Сохраняем значение до присваивания, в том числе в условии if.
            old = fresh(cmd.var)
            before = substitute(pre, cmd.var, old)
            value = substitute(cmd.expr, cmd.var, old)
            return And(before, BinOp("=", Var(cmd.var), value))
        if isinstance(cmd, (Assert, Assume)):
            if isinstance(cmd, Assert):
                emit("assert", pre, cmd.formula, path)
            return And(pre, cmd.formula)
        if isinstance(cmd, Seq):
            mid = visit(cmd.first, pre, wp(cmd.second, post), path + ".first")
            return visit(cmd.second, mid, post, path + ".second")
        if isinstance(cmd, If):
            yes = visit(cmd.then_branch, And(pre, cmd.cond), post, path + ".then")
            no = visit(cmd.else_branch, And(pre, Not(cmd.cond)), post, path + ".else")
            return Or(yes, no)
        if isinstance(cmd, While):
            # В произвольной итерации изменяемые переменные уже могут
            # отличаться от входных. Факты о прежних значениях остаются в pre.
            for name in sorted(_modified(cmd.body) & free_vars(pre)):
                pre = substitute(pre, name, fresh(name))
            head = And(pre, cmd.invariant)
            done = And(head, Not(cmd.cond))
            active = And(head, cmd.cond)
            emit("loop_exit", done, post, path)
            emit("loop_invariant", active, wp(cmd.body, cmd.invariant), path)

            variant = cmd.variant
            if variant is not None:
                emit("variant_nonnegative", active, BinOp(">=", variant, Const(0)), path)
                old = fresh("variant")
                active = And(active, BinOp("=", old, variant))

            after = visit(cmd.body, active, cmd.invariant, path + ".while_body")
            if variant is not None:
                emit("variant_decrease", after, BinOp("<", variant, old), path)
            return done
        raise TypeError(f"generator: неизвестная команда {type(cmd).__name__}")

    visit(program.body, program.requires, program.ensures, "program")
    return vcs
