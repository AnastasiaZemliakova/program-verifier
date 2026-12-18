from __future__ import annotations
from dataclasses import dataclass
from typing import List, Optional
from verifier.ast import (
    Program, Formula, Cmd, Skip, Assign, Seq,
    If, While, Assert, Assume, Not, And, Implies
)
from .normalizer import normalize
from verifier.wp import wp


@dataclass(frozen=True)
class VC:
    """Одно условие корректности."""
    name: str
    formula: Formula
    location: Optional[str] = None # для UI: откуда взялась VC

    def __str__(self) -> str:
        return f"{self.name}: {self.formula}"


def generate_vcs(program: Program) -> List[VC]:
    """
    Генерирует все VC:
    - requires → wp(body, ensures)
    - для каждого while: I ∧ ¬b → Q
    - для каждого while: I ∧ b → wp(body, I)
    - условия от assert
    """
    vcs: List[VC] = []

    # 1. Основное условие: requires -> wp(body, ensures)
    main_vc = Implies(
        program.requires,
        wp(program.body, program.ensures)
    )
    vcs.append(VC(
        name=f"{program.name}_correctness",
        formula=normalize(main_vc),
        location="program"
    ))

    # 2. VC для циклов (инварианты)
    _collect_loop_vcs(vcs, program.body, program.ensures, program.requires)

    # 3. VC для assert
    _collect_assert_vcs(vcs, program.body, program.requires)

    return vcs


def _collect_loop_vcs(vcs: List[VC], cmd: Cmd, post: Formula, context: Formula, path: str = "program") -> None:
    """
    Рекурсивный сбор VC для while-циклов.
    context — условие достижения текущей точки (path condition + внешние инварианты).
    """
    if isinstance(cmd, Seq):
        # Для c1 постусловием является wp(c2, post)
        # Контекст для c1 тот же, что и для всей Seq
        _collect_loop_vcs(vcs, cmd.first, wp(cmd.second, post), context, f"{path}.first")
        # Для c2 постусловие остаётся post, контекст тот же
        _collect_loop_vcs(vcs, cmd.second, post, context, f"{path}.second")

    elif isinstance(cmd, If):
        # Условие ветвления добавляется к контексту для соответствующей ветки
        _collect_loop_vcs(
            vcs, cmd.then_branch, post,
            And(context, cmd.cond),
            f"{path}.then"
        )
        _collect_loop_vcs(
            vcs, cmd.else_branch, post,
            And(context, Not(cmd.cond)),
            f"{path}.else"
        )

    elif isinstance(cmd, While):
        inv = cmd.invariant
        cond = cmd.cond

        # VC инициализации: context -> I
        init_vc = Implies(context, inv)
        vcs.append(VC(
            name=f"loop_init_{path}",
            formula=normalize(init_vc),
            location=path
        ))

        # VC выхода: I ∧ ¬b → post
        exit_vc = Implies(And(inv, Not(cond)), post)
        vcs.append(VC(
            name=f"loop_exit_{path}",
            formula=normalize(exit_vc),
            location=path
        ))

        # VC сохранения: I ∧ b → wp(body, I)
        preserve_vc = Implies(And(inv, cond), wp(cmd.body, inv))
        vcs.append(VC(
            name=f"loop_preserve_{path}",
            formula=normalize(preserve_vc),
            location=path
        ))

        # Рекурсия внутрь тела цикла
        # Новый контекст: текущий context + I ∧ b
        loop_body_context = And(context, And(inv, cond))
        _collect_loop_vcs(vcs, cmd.body, inv, loop_body_context, f"{path}.body")


def _collect_assert_vcs(vcs: List[VC], cmd: Cmd, context: Formula, path: str = "program") -> None:
    """
    Рекурсивный сбор VC для assert.
    context — условие пути (path condition), при котором достигается данная точка.
    """
    if isinstance(cmd, Seq):
        # Path condition не меняется в Seq (частичная корректность)
        _collect_assert_vcs(vcs, cmd.first, context, f"{path}.first")
        _collect_assert_vcs(vcs, cmd.second, context, f"{path}.second")

    elif isinstance(cmd, If):
        _collect_assert_vcs(vcs, cmd.then_branch, And(context, cmd.cond), f"{path}.then")
        _collect_assert_vcs(vcs, cmd.else_branch, And(context, Not(cmd.cond)), f"{path}.else")

    elif isinstance(cmd, While):
        # Внутри цикла контекст = I ∧ b
        loop_ctx = And(cmd.invariant, cmd.cond)
        _collect_assert_vcs(vcs, cmd.body, loop_ctx, f"{path}.while_body")

    elif isinstance(cmd, Assert):
        # VC для assert P: context → P
        vc = Implies(context, cmd.formula)
        vcs.append(VC(
            name=f"assert_{path}",
            formula=normalize(vc),
            location=path
        ))
    # Skip, Assign, Assume не генерируют assert-VC