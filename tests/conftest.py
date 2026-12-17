import pytest

from verifier.ast import Const, Program, Skip
from verifier.solver import PropSolver, Z3Solver
from verifier.vc import VC, generate_vcs


@pytest.fixture(scope="session")
def vc_generator():
    program = Program(Const(True), Const(True), Skip())
    try:
        generate_vcs(program)
    except NotImplementedError as error:
        if str(error) != "Генератор условий корректности ещё не реализован":
            raise
        pytest.skip("Генератор условий корректности ещё не реализован")
    return generate_vcs


@pytest.fixture(scope="session")
def z3_solver():
    return _require_solver(Z3Solver(), "Решатель Z3 ещё не реализован")


@pytest.fixture(scope="session")
def prop_solver():
    return _require_solver(PropSolver(), "Булевый решатель ещё не реализован")


def _require_solver(solver, stub_message):
    try:
        solver.solve([VC("trivial", Const(True))])
    except NotImplementedError as error:
        if str(error) != stub_message:
            raise
        pytest.skip(f"{type(solver).__name__} ещё не реализован")
    return solver
