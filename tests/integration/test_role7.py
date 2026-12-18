from pathlib import Path

import pytest

from verifier import verify
from verifier.parser import parse
from verifier.solver import Z3Solver
from verifier.vc import generate_vcs

EXAMPLES = Path(__file__).resolve().parents[2] / "examples"


@pytest.mark.parametrize("name, error", [
    ("gcd", "loop_exit"),
    ("derivative", "loop_preserve"),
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

