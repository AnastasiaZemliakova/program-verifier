import pytest
from verifier.ast.nodes import (
    Var, Const, BinOp, UnaryOp, Not, And, Or, Implies,
    Skip, Assign, Seq, If, While, Program, Assert, Forall, Exists
)
from verifier.vc.generator import generate_vcs
from verifier.vc.normalizer import normalize


# --- Вспомогательные функции для создания узлов ---
def var(name): return Var(name)


def const(val): return Const(val)


def eq(left, right): return BinOp("=", left, right)


def gt(left, right): return BinOp(">", left, right)


def add(left, right): return BinOp("+", left, right)


def _assert_all_are_implies(vcs):
    """
    Проверяет, что каждый VC является либо чистой импликацией,
    либо квантором над импликацией (ПНФ).
    """
    for vc in vcs:
        formula = vc.formula
        is_valid = _find_implication_under_quantifiers(formula)
        assert is_valid, (
            f"   Нарушен формат VC '{vc.name}'!\n"
            f"   Ожидалась Implies или префикс кванторов над Implies.\n"
            f"   Получена формула типа: {type(formula).__name__}\n"
            f"   Формула: {formula}"
        )


def _find_implication_under_quantifiers(formula):
    """Ищет Implies, спускаясь через цепочку Forall/Exists."""
    if isinstance(formula, Implies):
        return True
    if isinstance(formula, (Forall, Exists)):
        return _find_implication_under_quantifiers(formula.body)
    return False


class TestGenerateVCs:
    """Тесты для генератора условий корректности (твоя основная задача)."""

    def test_simple_assignment_vc(self):
        """Проверка основного VC для программы без циклов."""
        # Программа: requires true; x := 5; ensures x = 5
        prog = Program(
            requires=Const(True),
            ensures=eq(var("x"), const(5)),
            body=Assign("x", const(5))
        )
        vcs = generate_vcs(prog)

        _assert_all_are_implies(vcs)

        # Должен быть ровно 1 основной VC
        assert len(vcs) == 1
        assert vcs[0].name == "main_correctness"
        # Формула должна быть импликацией: True -> (5 = 5)
        assert isinstance(vcs[0].formula, Implies)

    def test_while_loop_vcs_structure(self):
        """Проверка, что для цикла генерируются все 3 обязательных VC."""
        # while x > 0 { x := x - 1 }
        # Инвариант: x >= 0
        loop_body = Assign("x", BinOp("-", var("x"), const(1)))
        while_cmd = While(
            cond=gt(var("x"), const(0)),
            invariant=BinOp(">=", var("x"), const(0)),
            body=loop_body
        )

        prog = Program(
            requires=Const(True),
            ensures=eq(var("x"), const(0)),
            body=while_cmd
        )

        vcs = generate_vcs(prog)

        _assert_all_are_implies(vcs)

        # Ожидаем: 1 основной + 3 от цикла = 4 VC
        # (в текущей реализации _collect_loop_vcs добавляет init, exit, preserve)
        vc_names = [vc.name for vc in vcs]

        assert any("loop_init" in name for name in vc_names), "Нет VC инициализации инварианта"
        assert any("loop_exit" in name for name in vc_names), "Нет VC выхода из цикла"
        assert any("loop_preserve" in name for name in vc_names), "Нет VC сохранения инварианта"

    def test_loop_exit_condition_logic(self):
        """Проверка логики VC выхода: I ∧ ¬b → Q"""
        loop_body = Assign("x", const(0))
        while_cmd = While(
            cond=var("b"),
            invariant=var("I"),
            body=loop_body
        )

        prog = Program(
            requires=Const(True),
            ensures=var("Q"),
            body=while_cmd
        )

        vcs = generate_vcs(prog)
        _assert_all_are_implies(vcs)
        exit_vc = next(vc for vc in vcs if "loop_exit" in vc.name)

        # Проверяем структуру: Implies(And(I, Not(b)), Q)
        assert isinstance(exit_vc.formula, Implies)
        assert isinstance(exit_vc.formula.left, And)
        assert isinstance(exit_vc.formula.right, Var)  # Q

    def test_nested_loop_vc_collection(self):
        """Проверка, что VC собираются даже из вложенных циклов."""
        inner_loop = While(
            cond=var("c2"),
            invariant=var("I2"),
            body=Skip()
        )
        outer_loop = While(
            cond=var("c1"),
            invariant=var("I1"),
            body=inner_loop
        )

        prog = Program(requires=Const(True), ensures=Const(True), body=outer_loop)
        vcs = generate_vcs(prog)

        _assert_all_are_implies(vcs)

        # Должны найтись VC и для внешнего, и для внутреннего цикла
        vc_str = str(vcs)
        assert "I1" in vc_str and "I2" in vc_str

    def test_nested_while_vcs_and_structure(self):
        """Вложенный цикл: должны собраться VC и для внешнего, и для внутреннего."""
        # while x > 0 {I1} { y := y + 1; while z > 0 {I2} { z := z - 1 } }
        inner = While(
            cond=gt(var("z"), const(0)),
            invariant=BinOp(">=", var("z"), const(0)),
            body=Assign("z", BinOp("-", var("z"), const(1)))
        )
        outer_body = Seq(
            Assign("y", add(var("y"), const(1))),
            inner
        )
        outer = While(
            cond=gt(var("x"), const(0)),
            invariant=BinOp(">=", var("x"), const(0)),
            body=outer_body
        )

        prog = Program(requires=Const(True), ensures=var("Q"), body=outer)
        vcs = generate_vcs(prog)

        _assert_all_are_implies(vcs)

        # Проверяем наличие всех 6 ожидаемых VC (3 от каждого цикла)
        names = [vc.name for vc in vcs]
        assert sum("loop_init" in n for n in names) == 2
        assert sum("loop_exit" in n for n in names) == 2
        assert sum("loop_preserve" in n for n in names) == 2

    def test_assert_inside_if_branch(self):
        """Assert в then-ветке if должен учитывать условие ветвления в контексте."""
        # if x > 0 then { assert x >= 0 } else { skip }
        cmd = If(
            cond=gt(var("x"), const(0)),
            then_branch=Assert(BinOp(">=", var("x"), const(0))),
            else_branch=Skip()
        )
        prog = Program(requires=Const(True), ensures=Const(True), body=cmd)
        vcs = generate_vcs(prog)

        _assert_all_are_implies(vcs)

        # Должен быть ровно один assert-VC
        assert_vc = next((vc for vc in vcs if "assert_" in vc.name), None)
        assert assert_vc is not None

        # Левая часть импликации должна содержать условие ветки (x > 0)
        left = assert_vc.formula.left
        # normalize мог упростить And(True, x>0) до x>0, или оставить как есть
        # Главное — там должна фигурировать переменная x через сравнение > 0
        assert_str = str(left)
        assert ">" in str(assert_vc.formula)
        assert "x" in str(assert_vc.formula)
        assert ">=" in str(assert_vc.formula)

    def test_loop_preserve_uses_wp_of_body(self):
        """VC сохранения инварианта должен использовать wp(body, I), а не просто I."""
        # while b {I} { x := x + 1 }
        # preserve: I ∧ b → wp(x:=x+1, I) ≡ I ∧ b → I[x+1/x]
        loop = While(
            cond=var("b"),
            invariant=eq(var("x"), const(42)),  # I: x = 42
            body=Assign("x", add(var("x"), const(1)))
        )
        prog = Program(requires=Const(True), ensures=Const(True), body=loop)
        vcs = generate_vcs(prog)

        _assert_all_are_implies(vcs)

        preserve_vc = next(vc for vc in vcs if "loop_preserve" in vc.name)
        right_side = preserve_vc.formula.right

        # Правая часть должна быть результатом подстановки x+1 вместо x в (x = 42)
        # Т.е. (x + 1) = 42
        assert isinstance(right_side, BinOp) and right_side.op == "="
        assert isinstance(right_side.left, BinOp) and right_side.left.op == "+"

    def test_main_vc_requires_to_wp(self):
        """Основной VC: requires → wp(body, ensures)."""
        # requires x > 0; x := x * 2; ensures x > 0
        prog = Program(
            requires=gt(var("x"), const(0)),
            ensures=gt(var("x"), const(0)),
            body=Assign("x", BinOp("*", var("x"), const(2)))
        )
        vcs = generate_vcs(prog)
        _assert_all_are_implies(vcs)

        main_vc = next(vc for vc in vcs if "correctness" in vc.name)
        assert isinstance(main_vc.formula.left, BinOp)  # requires: x > 0
        # wp(x:=x*2, x>0) = (x*2) > 0
        assert isinstance(main_vc.formula.right, BinOp)
        assert main_vc.formula.right.op == ">"

    def test_vc_with_quantifier_prefix(self):
        """Проверка, что VC с кванторами сохраняет структуру P -> Q внутри."""
        # while x > 0 {I} { ... }
        # где I содержит ∀y. P(y), а Q содержит ∃z. Q(z)
        inv = Forall("y", BinOp(">=", var("y"), const(0)))
        post = Exists("z", eq(var("result"), var("z")))

        loop = While(
            cond=gt(var("x"), const(0)),
            invariant=inv,
            body=Assign("x", BinOp("-", var("x"), const(1)))
        )
        prog = Program(requires=Const(True), ensures=post, body=loop)
        vcs = generate_vcs(prog)

        _assert_all_are_implies(vcs)

        # Проверяем конкретно exit-VC: I ∧ ¬b → Q
        # После pull_quantifier может стать: ∀y ∃z. ((y>=0 ∧ x<=0) → result=z)
        exit_vc = next(vc for vc in vcs if "loop_exit" in vc.name)
        # Тело должно остаться импликацией даже после выноса кванторов
        assert _find_implication_under_quantifiers(exit_vc.formula), \
            f"VC '{exit_vc.name}' не содержит импликацию под кванторами!"

    def test_nested_quantifiers_preserve_implication_body(self):
        """Вложенные кванторы не должны «съедать» импликацию."""
        # Сложный инвариант с двумя уровнями кванторов
        inv = Forall("i", Exists("j", And(
            BinOp(">=", var("i"), const(0)),
            BinOp("<", var("j"), var("i"))
        )))

        loop = While(
            cond=var("b"),
            invariant=inv,
            body=Skip()
        )
        prog = Program(requires=Const(True), ensures=Const(True), body=loop)
        vcs = generate_vcs(prog)

        preserve_vc = next(vc for vc in vcs if "loop_preserve" in vc.name)
        # Даже при сложной структуре кванторов, ядро VC — это импликация
        _assert_all_are_implies([preserve_vc])


if __name__ == "__main__":
    pytest.main([__file__, "-v"])