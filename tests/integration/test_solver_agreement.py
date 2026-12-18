from itertools import product

from hypothesis import given, settings, strategies as st

from verifier.ast import And, Assign, Const, If, Implies, Not, Or, Program, Var
from verifier.vc import VC
from verifier.wp import wp


TRUE = Const(True)
FALSE = Const(False)
NAMES = ("p", "q", "r")
ATOMS = st.sampled_from([FALSE, TRUE, *(Var(name) for name in NAMES)])
BOOLEAN_FORMULAS = st.recursive(
    ATOMS,
    lambda child: st.one_of(
        st.builds(Not, child),
        st.builds(And, child, child),
        st.builds(Or, child, child),
        st.builds(Implies, child, child),
    ),
    max_leaves=10,
)


def evaluates_to_true(formula, values):
    match formula:
        case Const(value):
            return value
        case Var(name):
            return values[name]
        case Not(inner):
            return not evaluates_to_true(inner, values)
        case And(left, right):
            return evaluates_to_true(left, values) and evaluates_to_true(right, values)
        case Or(left, right):
            return evaluates_to_true(left, values) or evaluates_to_true(right, values)
        case Implies(left, right):
            return not evaluates_to_true(left, values) or evaluates_to_true(right, values)
    raise TypeError(f"Формула за пределами булева фрагмента {formula!r}")


@settings(max_examples=100, deadline=None)
@given(formula=BOOLEAN_FORMULAS)
def test_solvers_agree_with_truth_table(z3_solver, prop_solver, assert_verdict, formula):
    valuations = (dict(zip(NAMES, bits)) for bits in product((False, True), repeat=len(NAMES)))
    is_valid = all(evaluates_to_true(formula, values) for values in valuations)
    expected = "proved" if is_valid else "failed"
    vc = VC("generated_boolean_formula", formula)

    for solver in (z3_solver, prop_solver):
        assert_verdict(solver.solve([vc]), expected, solver=type(solver).__name__, vcs=[vc])


def branching_programs(formula):
    cond = And(Var("gate"), formula)
    result = Var("result")
    post = And(Implies(cond, result), Implies(Not(cond), Not(result)))
    set_true = Assign("result", TRUE)
    set_false = Assign("result", FALSE)
    correct = Program(TRUE, post, If(cond, set_true, set_false))
    # При gate = false срабатывает else, а постусловие требует result = false.
    broken = Program(TRUE, post, If(cond, set_true, set_true))
    return correct, broken


@settings(max_examples=100, deadline=None)
@given(formula=BOOLEAN_FORMULAS)
def test_wp_on_correct_and_broken_programs(formula):
    correct, broken = branching_programs(formula)
    correct_pre = wp(correct.body, correct.ensures)
    broken_pre = wp(broken.body, broken.ensures)
    names = (*NAMES, "gate", "result")

    for bits in product((False, True), repeat=len(names)):
        values = dict(zip(names, bits))
        assert evaluates_to_true(correct_pre, values)
        assert evaluates_to_true(broken_pre, values) == (
            values["gate"] and evaluates_to_true(formula, values)
        )


@settings(max_examples=100, deadline=None)
@given(formula=BOOLEAN_FORMULAS)
def test_solvers_agree_on_correct_and_broken_programs(
    vc_generator, z3_solver, prop_solver, assert_verdict, formula,
):
    correct, broken = branching_programs(formula)
    for program, expected in ((correct, "proved"), (broken, "failed")):
        vcs = vc_generator(program)
        assert vcs
        for solver in (z3_solver, prop_solver):
            assert_verdict(solver.solve(vcs), expected, solver=type(solver).__name__, vcs=vcs)