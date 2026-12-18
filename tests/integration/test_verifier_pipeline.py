import pytest

from verifier.ast import While
from verifier.parser import ParseError, parse
from verifier.pipeline import verify
from verifier.vc import generate_vcs


@pytest.mark.parametrize("solver_fixture", ["z3_solver", "prop_solver"])
@pytest.mark.parametrize(
    ("source", "expected"),
    [
        pytest.param("requires p and q\nensures p\n{ skip }", "proved", id="valid"),
        pytest.param("requires p\nensures q\n{ skip }", "failed", id="invalid"),
    ],
)
def test_boolean_source_to_verdict(request, solver_fixture, source, expected, assert_verdict):
    solver = request.getfixturevalue(solver_fixture)
    verdict = verify(source, solver)

    assert_verdict(verdict, expected, solver=type(solver).__name__, source=source)
    if expected == "failed":
        assert verdict.model == {"p": True, "q": False}, verdict
        assert verdict.failed_vcs and verdict.failed_vcs[0].location == "program", verdict


@pytest.mark.parametrize(
    ("postcondition", "expected"),
    [
        pytest.param("x = 0", "proved", id="correct-countdown"),
        pytest.param("x = 1", "failed", id="incorrect-postcondition"),
    ],
)
def test_countdown_source_to_verdict(z3_solver, postcondition, expected, assert_verdict):
    source = f"""
requires x >= 0
ensures {postcondition}
{{ while x > 0 do {{ invariant x >= 0 }} {{ x := x - 1 }} }}
"""
    program = parse(source)
    assert isinstance(program.body, While), program
    vcs = generate_vcs(program)
    assert len(vcs) == 3, vcs

    verdict = verify(source, z3_solver)

    assert_verdict(verdict, expected, solver="Z3Solver", vcs=vcs, source=source)
    if expected == "failed":
        assert verdict.model == {"x": 0}, verdict
        assert verdict.failed_vcs and verdict.failed_vcs[0].name.startswith("loop_exit"), verdict


def test_invalid_source_is_rejected_by_pipeline(z3_solver):
    source = "requires true\nensures true\n{ x := }"

    with pytest.raises(ParseError, match=r"Unexpected token in expression.*line 3, column 8"):
        verify(source, z3_solver)
