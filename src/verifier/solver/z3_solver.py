from __future__ import annotations
from typing import List
from verifier.solver.base import Solver
from verifier.vc import VC
from verifier.verdict import Verdict

class Z3Solver(Solver):
    def __init__(self, timeout_ms: int = 5000):
        self.timeout_ms = timeout_ms

    def solve(self, vcs: List[VC]) -> Verdict:
        raise NotImplementedError("Роль 5 должна реализовать")