from __future__ import annotations
from verifier.parser import parse
from verifier.vc import generate_vcs
from verifier.solver.base import Solver
from verifier.verdict import Verdict


def verify(source: str, solver: Solver) -> Verdict:
    """
    Главная точка входа.
    1. Парсит исходный текст
    2. Генерирует VC
    3. Отдаёт их решателю
    4. Возвращает вердикт
    """
    program = parse(source)
    vcs = generate_vcs(program)
    return solver.solve(vcs)