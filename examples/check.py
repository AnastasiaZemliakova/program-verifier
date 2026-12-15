"""Проверка условий примеров независимо от незавершённого адаптера Z3."""
import operator
import sys
from pathlib import Path

import z3

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from verifier import ast
from verifier.parser import parse
from verifier.vc import generate_vcs

OPS = {"+": operator.add, "-": operator.sub, "*": operator.mul,
       "/": operator.truediv, "%": operator.mod, "=": operator.eq,
       "<": operator.lt, "<=": operator.le, ">": operator.gt, ">=": operator.ge}
LOGIC = {ast.And: z3.And, ast.Or: z3.Or, ast.Implies: z3.Implies}


def translate(node):
    if isinstance(node, ast.Var):
        return z3.Int(node.name)
    if isinstance(node, ast.Const):
        return z3.BoolVal(node.value) if isinstance(node.value, bool) else z3.IntVal(node.value)
    if isinstance(node, ast.BinOp):
        return OPS[node.op](translate(node.left), translate(node.right))
    if type(node) in LOGIC:
        return LOGIC[type(node)](translate(node.left), translate(node.right))
    if isinstance(node, ast.Not):
        return z3.Not(translate(node.formula))
    raise TypeError(node)


# Достижимые состояния перед ошибочным шагом из README.
CASES = {
    "gcd": ("loop_exit_1", dict(a=12, b=8, i=4, d=4)),
    "derivative": ("loop_invariant_2", dict(a1=0, a2=0, a3=1, b0=0, b1=0, i=2)),
    "simplify": ("loop_exit_1", dict(num=6, denom=8, n=3, m=4, i=5, d=2)),
}


def main():
    success = True
    for name, (failed_vc, state) in CASES.items():
        for suffix in ("", "_broken"):
            path = ROOT / "examples" / f"{name}{suffix}.imp"
            program = parse(path.read_text(encoding="utf-8"))
            vcs = generate_vcs(program)
            print(path.name)
            if len(vcs) != 3 or failed_vc not in {vc.name for vc in vcs}:
                raise ValueError(f"Изменился набор условий для {path.name}")
            for vc in vcs:
                solver = z3.Solver()
                solver.set(timeout=5000)
                solver.add(z3.Not(translate(vc.formula)))
                expected = z3.sat if suffix and vc.name == failed_vc else z3.unsat
                status = solver.check()
                print(f"  {vc.name}: {status}")
                if status != expected:
                    success = False
                    print(f"  Ожидалось {expected}")
                if expected == z3.sat:
                    # Повторный запрос с конкретным примером из документации.
                    solver.add(*(z3.Int(k) == v for k, v in state.items()))
                    if solver.check() != z3.sat:
                        print("  Контрпример не подтверждён")
                        success = False
                    else:
                        print("  Контрпример:", state)
    return 0 if success else 1


if __name__ == "__main__":
    sys.exit(main())
