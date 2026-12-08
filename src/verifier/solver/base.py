from __future__ import annotations
from abc import ABC, abstractmethod
from typing import List
from verifier.vc import VC
from verifier.verdict import Verdict


class Solver(ABC):
    """
    Абстрактный решатель.
    Любой новый решатель (Z3, свой пропозициональный и т.д.)
    должен реализовывать этот интерфейс.
    """
    @abstractmethod
    def solve(self, vcs: List[VC]) -> Verdict:
        """
        Принимает список Verification Conditions.
        Возвращает:
        - proved   — все VC общезначимы
        - failed   — хотя бы один VC опровергнут (есть модель)
        - unknown  — решатель не смог дать ответ
        """
        ...