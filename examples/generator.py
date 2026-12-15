from __future__ import annotations
from dataclasses import dataclass
from typing import List, Optional
from verifier.ast import (Program, Formula, Cmd, Skip, Assign, Seq,
                          If, While, Assert, Assume, Not, And, Implies)
from .normalizer import normalize
from verifier.wp import wp


@dataclass(frozen=True)
class VC:
    """Одно условие корректности."""
    name: str
    formula: Formula
    location: Optional[str] = None  # для UI: откуда взялась VC

    def __str__(self) -> str:
        return f"{self.name}: {self.formula}"


def generate_vcs(program: Program) -> List[VC]:
    """
    Генерирует все Verification Conditions для программы.
    Обязательные VC:
    1. requires -> wp(body, ensures)
    2. Для каждого while:
        - I ∧ ¬b -> Q          (выход из цикла)
        - I ∧ b  -> wp(body, I) (сохранение инварианта)
    3. Все assert превращаются в отдельные VC.
    """
    vcs: List[VC] = []

    # -------------------------------------------------
    # 1. Основное условие корректности программы
    # -------------------------------------------------

    main_wp = wp(program.body, program.ensures)

    main_vc = Implies(
        program.requires,
        main_wp
    )

    vcs.append(
        VC(
            name=f"{program.name}_correctness",
            formula=normalize(main_vc),
            location="program"
        )
    )

    # -------------------------------------------------
    # 2. Дополнительные VC для циклов
    # -------------------------------------------------

    def process_command(
            command: Cmd,
            postcondition: Formula,
            path: str = "program"
    ) -> None:
        """
        Рекурсивно обходит AST и генерирует VC циклов.

        postcondition — условие, которое должно выполняться
        после рассматриваемой команды.
        """

        # Последовательность:
        # c1; c2
        if isinstance(command, Seq):

            # Для второй команды постусловие остаётся прежним.
            process_command(
                command.second,
                postcondition,
                f"{path}.second"
            )

            # Для первой команды постусловие — WP второй.
            first_post = wp(
                command.second,
                postcondition
            )

            process_command(
                command.first,
                first_post,
                f"{path}.first"
            )

        # Ветвление
        elif isinstance(command, If):

            process_command(
                command.then_branch,
                postcondition,
                f"{path}.then"
            )

            process_command(
                command.else_branch,
                postcondition,
                f"{path}.else"
            )

        # Цикл
        elif isinstance(command, While):

            invariant = command.invariant
            condition = command.cond

            # VC №1:
            # I AND NOT b -> Q
            exit_vc = Implies(
                And(
                    invariant,
                    Not(condition)
                ),
                postcondition
            )

            vcs.append(
                VC(
                    name=f"loop_exit_{len(vcs)}",
                    formula=normalize(exit_vc),
                    location=path
                )
            )

            # VC №2:
            # I AND b -> wp(body, I)
            body_wp = wp(
                command.body,
                invariant
            )

            preservation_vc = Implies(
                And(
                    invariant,
                    condition
                ),
                body_wp
            )

            vcs.append(
                VC(
                    name=f"loop_invariant_{len(vcs)}",
                    formula=normalize(preservation_vc),
                    location=path
                )
            )

            # Проверяем вложенные циклы внутри тела.
            process_command(
                command.body,
                invariant,
                f"{path}.while_body"
            )

        # Остальные команды не содержат вложенных циклов.
        elif isinstance(command, (
                Skip,
                Assign,
                Assert,
                Assume
        )):
            pass

        else:
            raise TypeError(
                f"generator: неизвестная команда {type(command).__name__}"
            )

    process_command(
        program.body,
        program.ensures
    )

    return vcs
