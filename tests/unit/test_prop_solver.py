from verifier.ast import And, BinOp, Const, Implies, Var
from verifier.vc import VC


def test_prop_solver_proves_valid_implication(prop_solver, assert_verdict):
    p = Var("p")
    vc = VC("and_elimination", Implies(And(p, Var("q")), p))

    verdict = prop_solver.solve([vc])

    assert_verdict(verdict, "proved", solver="PropSolver", vcs=[vc])


def test_prop_solver_reports_failed_vc_and_counterexample(prop_solver, assert_verdict):
    p, q = Var("p"), Var("q")
    valid = VC("valid", Implies(p, p))
    invalid = VC("invalid", Implies(p, q), "program")

    verdict = prop_solver.solve([valid, invalid])

    assert_verdict(verdict, "failed", solver="PropSolver", vcs=[valid, invalid])
    assert verdict.failed_vcs == [invalid], verdict
    assert verdict.model == {"p": True, "q": False}, verdict


def test_prop_solver_reports_unsupported_arithmetic(prop_solver, assert_verdict):
    vc = VC("arithmetic", BinOp(">", Var("x"), Const(0)))

    verdict = prop_solver.solve([vc])

    assert_verdict(verdict, "unknown", solver="PropSolver", vcs=[vc])
    assert verdict.reason and vc.name in verdict.reason, verdict
    assert ">" in verdict.reason, verdict
