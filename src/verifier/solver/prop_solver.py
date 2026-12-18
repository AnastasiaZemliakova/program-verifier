
from __future__ import annotations

from typing import Dict, List, Optional, Tuple

from verifier.ast import (
    Var,
    Const,
    BinOp,
    UnaryOp,
    Not,
    And,
    Or,
    Implies,
)

from verifier.solver.base import Solver
from verifier.vc import VC
from verifier.verdict import Verdict


class UnsupportedFormula(Exception):
    """Формула не принадлежит чисто булевому фрагменту."""


# Преобразование AST в CNF методом Цейтина
class CNFEncoder:
    def __init__(self):
        self.clauses: List[List[int]] = []

        self.next_var = 1

        # Имя исходной переменной -> номер переменной SAT
        self.atom_to_var: Dict[str, int] = {}

    def new_var(self) -> int:
        var = self.next_var
        self.next_var += 1
        return var

    def encode_binary(
        self,
        left: int,
        right: int,
        operation: str,
    ) -> int:
        """
        Создаёт новую переменную z и кодирует
        эквивалентность z <-> (left operation right).
        """
        z = self.new_var()

        if operation == "and":
            self.clauses.extend([
                [-z, left],
                [-z, right],
                [z, -left, -right],
            ])

        elif operation == "or":
            self.clauses.extend([
                [z, -left],
                [z, -right],
                [-z, left, right],
            ])

        elif operation == "implies":
            self.clauses.extend([
                [z, left],
                [z, -right],
                [-z, -left, right],
            ])

        else:
            raise ValueError(f"Неизвестная операция: {operation}")

        return z

    def encode(self, formula) -> int:
        """
        Кодирует AST формулы в CNF методом Цейтина.

        Возвращает литерал, представляющий формулу.
        Отрицательное значение означает отрицание переменной.
        """

        # Булевы константы
        if isinstance(formula, Const):
            if type(formula.value) is not bool:
                raise UnsupportedFormula(
                    f"Небулева константа: {formula.value}"
                )

            var = self.new_var()

            self.clauses.append([
                var if formula.value else -var
            ])

            return var

        # Булевы переменные
        if isinstance(formula, Var):
            name = formula.name

            if name not in self.atom_to_var:
                self.atom_to_var[name] = self.new_var()

            return self.atom_to_var[name]

        # Логическое отрицание
        if isinstance(formula, Not):
            return -self.encode(formula.formula)

        # Унарные операции
        if isinstance(formula, UnaryOp):
            if formula.op.lower() in ("¬", "!", "not"):
                return -self.encode(formula.expr)

            raise UnsupportedFormula(
                f"Неподдерживаемая унарная операция: {formula.op}"
            )

        # Логическое И
        if isinstance(formula, And):
            left = self.encode(formula.left)
            right = self.encode(formula.right)

            return self.encode_binary(left, right, "and")

        # Логическое ИЛИ
        if isinstance(formula, Or):
            left = self.encode(formula.left)
            right = self.encode(formula.right)

            return self.encode_binary(left, right, "or")

        # Импликация
        if isinstance(formula, Implies):
            left = self.encode(formula.left)
            right = self.encode(formula.right)

            return self.encode_binary(left, right, "implies")

        # Поддержка логических BinOp из AST
        if isinstance(formula, BinOp):
            operations = {
                # AND
                "∧": "and",
                "&&": "and",
                "/\\": "and",
                "and": "and",

                # OR
                "∨": "or",
                "||": "or",
                "\\/": "or",
                "or": "or",

                # IMPLIES
                "->": "implies",
                "=>": "implies",
            }

            operation = operations.get(formula.op.lower())

            if operation is None:
                raise UnsupportedFormula(
                    f"Неподдерживаемая операция: {formula.op}"
                )

            left = self.encode(formula.left)
            right = self.encode(formula.right)

            return self.encode_binary(left, right, operation)

        raise UnsupportedFormula(
            f"Неподдерживаемый тип: {type(formula).__name__}"
        )

# DPLL
def simplify(
    clauses: List[List[int]],
    assignment: Dict[int, bool],
) -> Optional[List[List[int]]]:
    """
    Упрощает CNF с учётом присваивания.
    None означает противоречие.
    """

    result = []

    for clause in clauses:

        # Тавтологическая клауза всегда истинна
        literals = set(clause)

        if any(-lit in literals for lit in literals):
            continue

        new_clause = []
        satisfied = False

        for literal in clause:
            variable = abs(literal)

            if variable in assignment:
                if assignment[variable] == (literal > 0):
                    satisfied = True
                    break
            else:
                new_clause.append(literal)

        if satisfied:
            continue

        if not new_clause:
            return None

        result.append(new_clause)

    return result


def unit_propagate(
    clauses: List[List[int]],
    assignment: Dict[int, bool],
) -> Optional[List[List[int]]]:
    """
    Единичное распространение.
    Пока существует клауза из одного литерала,
    присваивает соответствующей переменной необходимое значение.
    """

    while True:
        clauses = simplify(clauses, assignment)

        if clauses is None:
            return None

        if not clauses:
            return []

        unit = None

        for clause in clauses:
            if len(clause) == 1:
                unit = clause[0]
                break

        if unit is None:
            return clauses

        variable = abs(unit)
        value = unit > 0

        assignment[variable] = value


def choose_variable(
    clauses: List[List[int]],
) -> Tuple[int, bool]:
    """
    Выбирает наиболее часто встречающуюся переменную.
    Сначала проверяется значение, соответствующее
    более часто встречающемуся знаку литерала.
    """

    counts: Dict[int, List[int]] = {}

    for clause in clauses:
        for literal in clause:

            variable = abs(literal)

            if variable not in counts:
                counts[variable] = [0, 0]

            if literal > 0:
                counts[variable][0] += 1
            else:
                counts[variable][1] += 1

    variable = max(
        counts,
        key=lambda v: sum(counts[v]),
    )

    preferred_value = counts[variable][0] >= counts[variable][1]

    return variable, preferred_value


def dpll(
    clauses: List[List[int]],
    assignment: Dict[int, bool],
) -> Tuple[bool, Optional[Dict[int, bool]]]:
    """
    DPLL.

    Возвращает:
        (True, assignment) — если формула выполнима;
        (False, None)      — если формула невыполнима.
    """

    assignment = assignment.copy()

    # 1. Единичное распространение
    clauses = unit_propagate(clauses, assignment)

    if clauses is None:
        return False, None

    # Все клаузы удовлетворены
    if not clauses:
        return True, assignment

    # 2. Выбор переменной
    variable, preferred_value = choose_variable(clauses)

    # 3. Ветвление
    for value in (preferred_value, not preferred_value):

        new_assignment = assignment.copy()
        new_assignment[variable] = value

        is_sat, result = dpll(
            clauses,
            new_assignment,
        )

        if is_sat:
            return True, result

    return False, None

# Пропозициональный решатель
class PropSolver(Solver):

    def solve(self, vcs: List[VC]) -> Verdict:
        """
        Проверяет общезначимость VC.
        Останавливается при обнаружении первого контрпримера.
        """

        unsupported = []

        for vc in vcs:
            encoder = CNFEncoder()

            try:
                root = encoder.encode(vc.formula)

                # Проверяем отрицание VC
                encoder.clauses.append([-root])

                is_sat, assignment = dpll(
                    encoder.clauses,
                    {},
                )

                if is_sat:
                    model = {
                        name: assignment.get(var, False)
                        for name, var in encoder.atom_to_var.items()
                    }

                    return Verdict(
                        status="failed",
                        model=model,
                        failed_vcs=[vc],
                    )

            except UnsupportedFormula as exc:
                unsupported.append(f"{vc.name}: {exc}")

        if unsupported:
            return Verdict(
                status="unknown",
                reason="; ".join(unsupported),
            )

        return Verdict(status="proved")
