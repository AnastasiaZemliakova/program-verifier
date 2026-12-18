import pytest

from verifier.solver import PropSolver, Z3Solver
from verifier.vc import generate_vcs


@pytest.fixture(scope="session")
def vc_generator():
    return generate_vcs


@pytest.fixture(scope="session")
def z3_solver():
    return Z3Solver()


@pytest.fixture(scope="session")
def prop_solver():
    return PropSolver()


@pytest.fixture(scope="session")
def assert_verdict():
    def check(verdict, expected, *, solver, vcs=(), source=None):
        if verdict.status == expected:
            return

        conditions = verdict.failed_vcs or vcs
        lines = [f"{solver}: ожидался вердикт {expected!r}, получен {verdict.status!r}."]
        if verdict.reason:
            lines.append(f"Причина: {verdict.reason}")
        if verdict.model is not None:
            lines.append(f"Контрпример: {verdict.model!r}")
        if conditions:
            lines.append("Условия корректности:")
            for vc in conditions:
                location = f" ({vc.location})" if vc.location else ""
                lines.append(f"  {vc.name}{location}: {vc.formula!r}")
        if source is not None:
            lines.append(f"Исходная программа:\n{source.strip()}")
        pytest.fail("\n".join(lines), pytrace=False)

    return check