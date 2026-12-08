from __future__ import annotations
from typing import List
from verifier.solver.base import Solver
from verifier.vc import VC
from verifier.verdict import Verdict

class PropSolver(Solver):
    """
    Решатель только для чисто булевых VC.
    Нужен для кросс-проверки с Z3
    """
    def solve(self, vcs: List[VC]) -> Verdict:
        raise NotImplementedError("Роль 6 должна реализовать")