from pathlib import Path

import pytest

from verifier import verify
from verifier.ast import Const
from verifier.parser import parse
from verifier.solver import Z3Solver
from verifier.vc import VC, generate_vcs
from verifier.wp import substitute

EXAMPLES = Path(__file__).resolve().parents[2] / "examples"


@pytest.mark.parametrize("name, error", [
    ("gcd", "loop_exit"),
    ("derivative", "loop_invariant"),
    ("simplify", "loop_exit"),
])
def test_annotated_pair(name, error):
    solver = Z3Solver()
    for suffix in ("", "_broken"):
        source = (EXAMPLES / f"{name}{suffix}.imp").read_text(encoding="utf-8")
        verdict = verify(source, solver)
        if suffix:
            assert verdict.is_failed() and verdict.model
            assert verdict.failed_vcs[0].name.startswith(error)
        else:
            assert verdict.is_proved(), verdict

        # solve() останавливается на первой ошибке. Проверяем также остальные VC.
        for vc in generate_vcs(parse(source)):
            expected = "failed" if suffix and vc.name.startswith(error) else "proved"
            assert solver.solve([vc]).status == expected, vc.name


@pytest.mark.parametrize("name, state", [
    ("gcd", dict(a=12, b=8, i=4, d=4)),
    ("derivative", dict(a1=0, a2=0, a3=1, b0=0, b1=0, i=2)),
    ("simplify", dict(num=6, denom=8, n=3, m=4, i=5, d=2)),
])
def test_documented_counterexample(name, state):
    """Проверяем именно пример из README, независимо от выбора модели Z3."""
    source = (EXAMPLES / f"{name}_broken.imp").read_text(encoding="utf-8")
    solver = Z3Solver()
    failed, = verify(source, solver).failed_vcs
    formula = failed.formula
    for variable, value in state.items():
        formula = substitute(formula, variable, Const(value))
    assert solver.solve([VC(failed.name, formula)]).is_failed()
