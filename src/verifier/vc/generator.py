from __future__ import annotations
from dataclasses import dataclass
from typing import List, Optional
from verifier.ast import (
    Program, Formula, Cmd, Skip, Assign, Seq,
    If, While, Assert, Assume, Not, And, Implies,
    Var, Const, BinOp,
)
from .normalizer import normalize
from verifier.wp.wp import wp, free_vars, fresh_name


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


def _collect_loop_vcs(
    vcs: List[VC],
    cmd: Cmd,
    post: Formula,
    context: Formula,
    path: str = "program",
    prefix: Optional[Cmd] = None,
    path_context: Optional[Formula] = None,
) -> None:
    """
    Собирает VC для циклов.

    context — предусловие программы.
    prefix — команды, выполненные до текущей точки.
    path_context — условие пути выполнения в текущем состоянии.
    """
    if prefix is None:
        prefix = Skip()

    if path_context is None:
        path_context = Const(True)

    if isinstance(cmd, Seq):
        # Первая команда выполняется до второй.
        _collect_loop_vcs(
            vcs,
            cmd.first,
            wp(cmd.second, post),
            context,
            f"{path}.first",
            prefix,
            path_context,
        )

        # Учитываем состояние после выполнения первой команды.
        if isinstance(cmd.first, While):
            modified = _modified_vars(cmd.first.body)

            # Условия пути, зависящие от изменяемых циклом переменных,
            # нельзя автоматически переносить за цикл.
            if free_vars(path_context) & modified:
                stable_path_context = Const(True)
            else:
                stable_path_context = path_context

            next_path_context = And(
                stable_path_context,
                And(
                    cmd.first.invariant,
                    Not(cmd.first.cond),
                ),
            )

            clean_prefix = _remove_stale_assumptions(
                prefix,
                modified,
            )

            next_prefix = _append_command(
                clean_prefix,
                _command_after(cmd.first),
            )
        else:
            next_path_context = wp(cmd.first, path_context)
            next_prefix = _append_command(prefix, cmd.first)

        _collect_loop_vcs(
            vcs,
            cmd.second,
            post,
            context,
            f"{path}.second",
            next_prefix,
            next_path_context,
        )

    elif isinstance(cmd, If):
        then_prefix = _append_command(prefix, Assume(cmd.cond))
        else_prefix = _append_command(prefix, Assume(Not(cmd.cond)))

        then_path_context = And(path_context, cmd.cond)
        else_path_context = And(path_context, Not(cmd.cond))

        _collect_loop_vcs(
            vcs,
            cmd.then_branch,
            post,
            context,
            f"{path}.then",
            then_prefix,
            then_path_context,
        )
        _collect_loop_vcs(
            vcs,
            cmd.else_branch,
            post,
            context,
            f"{path}.else",
            else_prefix,
            else_path_context,
        )

    elif isinstance(cmd, While):
        inv = cmd.invariant
        cond = cmd.cond

        # 1. Инициализация инварианта.
        # Предусловие должно обеспечивать инвариант при входе в цикл.
        init_vc = Implies(
            context,
            wp(prefix, inv),
        )

        vcs.append(VC(
            name=f"loop_init_{path}",
            formula=normalize(init_vc),
            location=path,
        ))

        # 2. Выход из цикла.
        # Сохраняем только те условия пути, переменные которых
        # не изменяются телом цикла.
        modified = _modified_vars(cmd.body)

        if free_vars(path_context) & modified:
            stable_path_context = Const(True)
        else:
            stable_path_context = path_context

        exit_vc = Implies(
            And(
                stable_path_context,
                And(inv, Not(cond)),
            ),
            post,
        )

        vcs.append(VC(
            name=f"loop_exit_{path}",
            formula=normalize(exit_vc),
            location=path,
        ))

        # 3. Сохранение инварианта.
        preserve_vc = Implies(
            And(inv, cond),
            wp(cmd.body, inv),
        )

        vcs.append(VC(
            name=f"loop_preserve_{path}",
            formula=normalize(preserve_vc),
            location=path,
        ))

        # 4. Проверки variant.
        if cmd.variant is not None:
            variant = cmd.variant

            nonnegative_vc = Implies(
                And(inv, cond),
                BinOp(">=", variant, Const(0)),
            )

            vcs.append(VC(
                name=f"variant_nonnegative_{path}",
                formula=normalize(nonnegative_vc),
                location=path,
            ))

            forbidden = (
                free_vars(variant)
                | free_vars(inv)
                | free_vars(cond)
                | _modified_vars(cmd.body)
            )

            snapshot_name = fresh_name(
                f"variant_before_{path.replace('.', '_')}",
                forbidden,
            )

            snapshot = Var(snapshot_name)
            decrease_post = BinOp("<", variant, snapshot)

            decrease_vc = Implies(
                And(
                    And(inv, cond),
                    BinOp("=", snapshot, variant),
                ),
                wp(cmd.body, decrease_post),
            )

            vcs.append(VC(
                name=f"variant_decrease_{path}",
                formula=normalize(decrease_vc),
                location=path,
            ))

        # 5. Проверяем циклы внутри тела текущего цикла.
        loop_body_prefix = _append_command(
            prefix,
            Assume(And(inv, cond)),
        )

        loop_body_path_context = And(
            stable_path_context,
            And(inv, cond),
        )

        _collect_loop_vcs(
            vcs,
            cmd.body,
            inv,
            context,
            f"{path}.body",
            loop_body_prefix,
            loop_body_path_context,
        )


def _append_command(prefix: Cmd, command: Cmd) -> Cmd:
    """Добавляет команду к уже выполненному префиксу."""
    return Seq(prefix, command)


def _command_after(command: Cmd) -> Cmd:
    """
    При переходе за цикл используем условие его выхода:
    инвариант и отрицание условия цикла.
    """
    if isinstance(command, While):
        return Assume(
            And(command.invariant, Not(command.cond))
        )
    return command

def _modified_vars(command: Cmd) -> set[str]:
    """Возвращает переменные, которые может изменить команда."""
    if isinstance(command, Assign):
        return {command.var}

    if isinstance(command, Seq):
        return (
            _modified_vars(command.first)
            | _modified_vars(command.second)
        )

    if isinstance(command, If):
        return (
            _modified_vars(command.then_branch)
            | _modified_vars(command.else_branch)
        )

    if isinstance(command, While):
        return _modified_vars(command.body)

    return set()

def _remove_stale_assumptions(
    command: Cmd,
    modified: set[str],
) -> Cmd:
    """
    Удаляет Assume, условия которых могут стать неверными
    после изменения переменных.
    """
    if isinstance(command, Assume):
        if free_vars(command.formula) & modified:
            return Skip()
        return command

    if isinstance(command, Seq):
        return Seq(
            _remove_stale_assumptions(command.first, modified),
            _remove_stale_assumptions(command.second, modified),
        )

    return command


def _collect_assert_vcs(
    vcs: List[VC],
    cmd: Cmd,
    context: Formula,
    path: str = "program",
    prefix: Optional[Cmd] = None,
) -> None:
    """
    Собирает VC для assert с учётом команд,
    выполненных до точки проверки.

    prefix — последовательность команд перед текущей точкой.
    context — начальное предусловие программы.
    """
    if prefix is None:
        prefix = Skip()

    if isinstance(cmd, Seq):
        # Проверяем assert в первой команде.
        _collect_assert_vcs(
            vcs,
            cmd.first,
            context,
            f"{path}.first",
            prefix,
        )

        # Для второй команды учитываем выполнение первой.
        if isinstance(cmd.first, While):
            # Цикл может изменить переменные из условий предыдущих веток.
            modified = _modified_vars(cmd.first.body)

            # Убираем условия ветвления, которые больше не гарантированы.
            clean_prefix = _remove_stale_assumptions(
                prefix,
                modified,
            )

            next_prefix = _append_command(
                clean_prefix,
                _command_after(cmd.first),
            )
        else:
            next_prefix = _append_command(
                prefix,
                _command_after(cmd.first),
            )

        _collect_assert_vcs(
            vcs,
            cmd.second,
            context,
            f"{path}.second",
            next_prefix,
        )

    elif isinstance(cmd, If):
        # В каждой ветке учитываем условие её достижения.
        then_prefix = _append_command(
            prefix,
            Assume(cmd.cond),
        )
        else_prefix = _append_command(
            prefix,
            Assume(Not(cmd.cond)),
        )

        _collect_assert_vcs(
            vcs,
            cmd.then_branch,
            context,
            f"{path}.then",
            then_prefix,
        )

        _collect_assert_vcs(
            vcs,
            cmd.else_branch,
            context,
            f"{path}.else",
            else_prefix,
        )

    elif isinstance(cmd, While):
        # Внутри тела цикла предполагаем инвариант
        loop_prefix = _append_command(
            prefix,
            Assume(And(cmd.invariant, cmd.cond)),
        )

        _collect_assert_vcs(
            vcs,
            cmd.body,
            context,
            f"{path}.while_body",
            loop_prefix,
        )

    elif isinstance(cmd, Assert):
        # Проверяем assert после всех команд префикса.
        vc = Implies(
            context,
            wp(prefix, cmd.formula),
        )

        vcs.append(VC(
            name=f"assert_{path}",
            formula=normalize(vc),
            location=path,
        ))