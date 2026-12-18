from __future__ import annotations

from fractions import Fraction
from typing import Dict, List, Optional, Set, Tuple, Union
import z3

from verifier.ast import (
    Formula, Expr, Var, Const, BinOp, UnaryOp,
    Not, And, Or, Implies, Forall, Exists,
)
from verifier.solver.base import Solver
from verifier.vc import VC
from verifier.verdict import Verdict

Value = Union[int, bool, Fraction, str]

class Z3Solver(Solver):

    def __init__(self, timeout_ms: int = 5000, seed: int = 42, retry_on_timeout: bool = True):
        self.timeout_ms = timeout_ms
        self.seed = seed
        self.retry_on_timeout = retry_on_timeout
        self.last_smtlib_dumps: Dict[str, str] = {}

    def solve(self, vcs: List[VC]) -> Verdict:
        self.last_smtlib_dumps.clear()
        unknown_reasons: List[str] = []
        unknown_vcs: List[VC] = []

        for vc in vcs:
            status, solver, free_vars, smt2 = self._check_single_vc(vc, self.timeout_ms)

            if (
                status == z3.unknown
                and self.retry_on_timeout
                and solver.reason_unknown() == "timeout"
            ):
                status, solver, free_vars, smt2 = self._check_single_vc(vc, self.timeout_ms * 2)

            self.last_smtlib_dumps[vc.name] = smt2

            if status == z3.sat:
                cex = self._extract_counterexample(solver.model(), free_vars, None)
                return self._build_failed_verdict(vc, cex)

            if status == z3.unknown:
                reason = self._format_unknown_reason(solver.reason_unknown())
                loc = f" ({vc.location})" if vc.location else ""
                unknown_reasons.append(f"{vc.name}{loc}: {reason}")
                unknown_vcs.append(vc)

        if unknown_reasons:
            return self._build_unknown_verdict("; ".join(unknown_reasons), unknown_vcs)

        return self._build_proved_verdict()
    # ------------------------------------------------------------------
    # Проверка одного VC
    # ------------------------------------------------------------------

    def _check_single_vc(
        self, vc: VC, timeout_ms: int
    ) -> Tuple[z3.CheckSatResult, z3.Solver, Dict[str, z3.ExprRef], str]:
        free_vars: Dict[str, z3.ExprRef] = {}
        bound_vars: Dict[str, z3.ExprRef] = {}

        # Корень vc.formula всегда находится в булевом контексте (expect_bool=True)
        z3_vc = self._translate(vc.formula, free_vars, bound_vars, expect_bool=True)

        solver = z3.Solver()
        solver.set("timeout", timeout_ms)
        solver.set("random_seed", self.seed)

        negated_vc = z3.simplify(z3.Not(z3_vc))
        solver.add(negated_vc)

        smt2_dump = solver.to_smt2()
        status = solver.check()
        return status, solver, free_vars, smt2_dump

    # ------------------------------------------------------------------
    # Трансляция verifier.ast -> Z3
    # ------------------------------------------------------------------

    def _get_var(
        self,
        name: str,
        free_vars: Dict[str, z3.ExprRef],
        bound_vars: Dict[str, z3.ExprRef],
        expect_bool: bool,
    ) -> z3.ExprRef:
        expected_sort = z3.BoolSort() if expect_bool else z3.IntSort()

        # 1. Сначала связанные переменные кванторов
        if name in bound_vars:
            var = bound_vars[name]
            if var.sort() != expected_sort:
                raise TypeError(
                    f"Variable '{name}' is used with incompatible types: "
                    f"expected {expected_sort}, got {var.sort()}"
                )
            return var

        # 2. Свободные переменные программы
        if name not in free_vars:
            if expect_bool:
                free_vars[name] = z3.Bool(name)
            else:
                free_vars[name] = z3.Int(name)

        # 3. Проверяем, что переменная не используется с разными типами
        var = free_vars[name]
        if var.sort() != expected_sort:
            raise TypeError(
                f"Variable '{name}' is used with incompatible types: "
                f"expected {expected_sort}, got {var.sort()}"
            )
        return var
    
    @staticmethod
    def _is_boolean_node(node: Union[Formula, Expr]) -> bool:
        """Определяет, возвращает ли AST-узел булево значение."""

        if isinstance(node, (Not, And, Or, Implies, Forall, Exists)):
            return True

        if isinstance(node, Const):
            return isinstance(node.value, bool)

        if isinstance(node, BinOp):
            logical_ops = {
                "&&", "||", "and", "or",
                "->", "=>", "∧", "∨", "/\\", "\\/",
            }
            comparison_ops = {
                "=", "==", "!=", "<", "<=", ">", ">=",
            }
            return node.op in logical_ops or node.op in comparison_ops

        return False
    
    def _translate(
        self,
        node: Union[Formula, Expr],
        free_vars: Dict[str, z3.ExprRef],
        bound_vars: Dict[str, z3.ExprRef],
        expect_bool: bool = False,
    ) -> z3.ExprRef:
        # Константы: bool (True/False) или int
        if isinstance(node, Const):
            # В Python isinstance(True, int) == True, поэтому bool проверяем первым!
            if isinstance(node.value, bool):
                return z3.BoolVal(node.value)
            if isinstance(node.value, int):
                return z3.IntVal(node.value)
            if isinstance(node.value, (float, Fraction)):
                return z3.RealVal(str(node.value))
            raise ValueError(f"Unsupported Const value: {node.value!r}")

        # Переменная
        if isinstance(node, Var):
            return self._get_var(node.name, free_vars, bound_vars, expect_bool)

        # Логические связки (аргументы всегда в булевом контексте)
        if isinstance(node, Not):
            inner = getattr(node, "formula", getattr(node, "arg", None))
            return z3.Not(self._translate(inner, free_vars, bound_vars, expect_bool=True))

        if isinstance(node, And):
            return z3.And(
                self._translate(node.left, free_vars, bound_vars, expect_bool=True),
                self._translate(node.right, free_vars, bound_vars, expect_bool=True),
            )

        if isinstance(node, Or):
            return z3.Or(
                self._translate(node.left, free_vars, bound_vars, expect_bool=True),
                self._translate(node.right, free_vars, bound_vars, expect_bool=True),
            )

        if isinstance(node, Implies):
            return z3.Implies(
                self._translate(node.left, free_vars, bound_vars, expect_bool=True),
                self._translate(node.right, free_vars, bound_vars, expect_bool=True),
            )

        # Кванторы: Forall(var, body), Exists(var, body)
        if isinstance(node, (Forall, Exists)):
            q_var = z3.Int(node.var)
            new_bound = {**bound_vars, node.var: q_var}
            body = self._translate(node.body, free_vars, new_bound, expect_bool=True)
            return z3.ForAll([q_var], body) if isinstance(node, Forall) else z3.Exists([q_var], body)

        # Унарный минус: UnaryOp('-', expr)
        if isinstance(node, UnaryOp):
            operand = getattr(node, "operand", getattr(node, "expr", None))
            val = self._translate(operand, free_vars, bound_vars, expect_bool=False)
            if node.op == "-":
                return -val
            raise NotImplementedError(f"Unknown UnaryOp: {node.op}")

        # Бинарные операции: BinOp(op, left, right)
        if isinstance(node, BinOp):
            op = node.op
            # Логические операторы (булевый контекст)
            logical_ops = {
                "&&", "||", "and", "or", "->", "=>", "∧", "∨", "/\\", "\\/",
            }
            if op in logical_ops or op.lower() in {"and", "or"}:
                l = self._translate(node.left, free_vars, bound_vars, expect_bool=True)
                r = self._translate(node.right, free_vars, bound_vars, expect_bool=True)

                if op in {"&&", "and", "∧", "/\\"} or op.lower() == "and":
                    return z3.And(l, r)
                if op in {"||", "or", "∨", "\\/"} or op.lower() == "or":
                    return z3.Or(l, r)
                if op in {"->", "=>"}:
                    return z3.Implies(l, r)

            # Арифметика и сравнения
            if op in {"=", "==","!="}:
                left_is_bool = self._is_boolean_node(node.left)
                right_is_bool = self._is_boolean_node(node.right)
                if left_is_bool or right_is_bool:
                    l = self._translate(node.left, free_vars, bound_vars, expect_bool=True)
                    r = self._translate(node.right, free_vars, bound_vars, expect_bool=True)
                else:
                    l = self._translate(node.left, free_vars, bound_vars, expect_bool=False)
                    r = self._translate(node.right, free_vars, bound_vars, expect_bool=False)
                if op == "!=": return l != r
                return l == r
            l = self._translate(node.left, free_vars, bound_vars, expect_bool=False)
            r = self._translate(node.right, free_vars, bound_vars, expect_bool=False)

            if op == "+":
                return l + r
            if op == "-":
                return l - r
            if op == "*":
                return l * r
            if op == "/":
                return l / r
            if op == "%":
                return l % r
            if op == "<":
                return l < r
            if op == "<=":
                return l <= r
            if op == ">":
                return l > r
            if op == ">=":
                return l >= r
            raise NotImplementedError(f"Unknown BinOp: {op}")
        raise NotImplementedError(f"Unknown AST node: {type(node).__name__}")

    # ------------------------------------------------------------------
    # Модель и вердикты
    # ------------------------------------------------------------------

    def _extract_counterexample(
        self,
        model: z3.ModelRef,
        free_vars: Dict[str, z3.ExprRef],
        input_vars: Optional[Set[str]],
    ) -> Dict[str, Value]:
        target_names = input_vars if input_vars is not None else set(free_vars.keys())
        cex: Dict[str, Value] = {}
        for name in sorted(target_names):
            if name in free_vars:
                val = model.eval(free_vars[name], model_completion=True)
                cex[name] = self._z3_val_to_python(val)
        return cex

    @staticmethod
    def _z3_val_to_python(val: z3.ExprRef) -> Value:
        if z3.is_int_value(val):
            return val.as_long()
        if z3.is_rational_value(val):
            return Fraction(val.numerator_as_long(), val.denominator_as_long())
        if z3.is_true(val):
            return True
        if z3.is_false(val):
            return False
        return str(val)

    @staticmethod
    def _format_unknown_reason(raw_reason: str) -> str:
        if raw_reason == "timeout":
            return "превышено время ожидания решателя (таймаут)"
        if "incomplete" in raw_reason:
            return f"неполная теория решателя ({raw_reason})"
        return raw_reason

    @staticmethod
    def _build_proved_verdict() -> Verdict:
        return Verdict(status="proved")

    @staticmethod
    def _build_failed_verdict(vc: VC, counterexample: Dict[str, Value]) -> Verdict:
        return Verdict(
            status="failed",
            model=counterexample,
            failed_vcs=[vc],
        )

    @staticmethod
    def _build_unknown_verdict(
        reason: str,
        unknown_vcs: List[VC]
    ) -> Verdict:
        return Verdict(
            status="unknown",
            reason=reason,
            unknown_vcs=unknown_vcs,
        )