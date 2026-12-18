import pytest

from verifier.parser import parse
from verifier.solver import Z3Solver
from verifier.vc import generate_vcs


def conditions(body, requires="true", ensures="true"):
    return generate_vcs(parse(f"requires {requires} ensures {ensures} {{ {body} }}"))


def test_assertions_use_current_state_and_both_branches():
    vcs = conditions("""
        y := x + 1;
        if y > 0 then { assert x >= 0 } else { assert x < 0 };
        assume y = 4;
        assert x = 3
    """)
    checks = [vc for vc in vcs if vc.name.startswith("assert_")]
    assert len(checks) == 3
    assert len({vc.location for vc in checks}) == 3
    assert Z3Solver().solve(vcs).is_proved()


def test_assert_failure_has_its_own_counterexample():
    vcs = conditions("x := 1; assert x = 2; assume false")
    check, = [vc for vc in vcs if vc.name.startswith("assert_")]
    verdict = Z3Solver().solve([check])
    assert verdict.is_failed()
    assert verdict.model["x"] == 1


def test_unreachable_assert():
    vcs = conditions("assume false; assert false")
    assert Z3Solver().solve(vcs).is_proved()


def test_loop_exit_in_each_branch_uses_its_guard():
    vcs = conditions("""
        if x > 0 then {
            while false do { invariant true } { skip };
            result := x
        } else {
            while false do { invariant true } { skip };
            result := 0 - x
        }
    """, ensures="result >= 0")
    assert Z3Solver().solve(vcs).is_proved()


def test_guard_is_not_reapplied_after_loop_changes_variable():
    vcs = conditions("""
        if x > 0 then {
            while x > 0 do { invariant x >= 0 } { x := x - 1 };
            assert x > 0
        } else { skip }
    """)
    checks = [vc for vc in vcs if vc.name.startswith("assert_")]
    assert checks and Z3Solver().solve(checks).is_failed()
    assert Z3Solver().solve(vcs).is_failed()


@pytest.mark.parametrize("variant, body, failed", [
    ("x", "x := x - 1", None),
    ("0 - x", "x := x + 1", "variant_nonnegative"),
    ("x", "skip", "variant_decrease"),
    ("x", "x := x + 1", "variant_decrease"),
    ("x", "if x > 1 then { x := x - 1 } else { skip }", "variant_decrease"),
])
def test_variant(variant, body, failed):
    vcs = conditions(
        f"while x > 0 do {{ invariant x >= 0; variant {variant} }} {{ {body} }}",
        requires="x >= 0",
    )
    assert sum(vc.name.startswith("variant_") for vc in vcs) == 2
    failures = [vc.name.rsplit("_", 1)[0] for vc in vcs if Z3Solver().solve([vc]).is_failed()]
    assert failures == ([] if failed is None else [failed])


def test_nested_loop_does_not_replace_outer_variant_snapshot():
    vcs = conditions("""
        while x > 0 do { invariant x >= 0; variant x } {
            y := 2;
            while y > 0 do { invariant y >= 0; variant y } {
                assert y > 0;
                y := y - 1
            };
            x := x - 1
        }
    """, requires="x >= 0")
    assert len({vc.name for vc in vcs}) == len(vcs) == 10
    assert Z3Solver().solve(vcs).is_proved()


def test_variant_optional_and_guarded():
    vcs = conditions("while true do { invariant true } { skip }")
    assert not any(vc.name.startswith("variant_") for vc in vcs)
    empty = conditions("while false do { invariant true; variant -1 } { skip }")
    assert Z3Solver().solve(empty).is_proved()
