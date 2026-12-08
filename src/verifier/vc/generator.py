from __future__ import annotations
from dataclasses import dataclass
from typing import List, Optional
from verifier.ast import Program, Formula, While
from verifier.wp import wp


@dataclass(frozen=True)
class VC:
    """Одно условие корректности."""
    name: str
    formula: Formula
    location: Optional[str] = None      # для UI: откуда взялась VC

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
    raise NotImplementedError("Роль 4 должна реализовать")