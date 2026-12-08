from __future__ import annotations
from dataclasses import dataclass
from typing import Union, List, Optional

# Выражения
@dataclass(frozen=True)
class Var:
    name: str

@dataclass(frozen=True)
class Const:
    value: int | float | bool         

@dataclass(frozen=True)
class BinOp:
    op: str # "+", "-", "*", "/", "%", "=", "<", "<=", ">", ">=", "∧", "∨", "->"
    left: Expr
    right: Expr

@dataclass(frozen=True)
class UnaryOp:
    op: str    # "¬", "-"
    expr: Expr
Expr = Union[Var, Const, BinOp, UnaryOp]

# Формулы (логика предикатов)
@dataclass(frozen=True)
class Not:
    formula: Formula

@dataclass(frozen=True)
class And:
    left: Formula
    right: Formula

@dataclass(frozen=True)
class Or:
    left: Formula
    right: Formula

@dataclass(frozen=True)
class Implies:
    left: Formula
    right: Formula

@dataclass(frozen=True)
class Forall:
    var: str
    body: Formula

@dataclass(frozen=True)
class Exists:
    var: str
    body: Formula

# Formula — это либо Expr (атомарная), либо составная
Formula = Union[Expr, Not, And, Or, Implies, Forall, Exists]

# Команды
@dataclass(frozen=True)
class Skip:
    pass

@dataclass(frozen=True)
class Assign:
    var: str
    expr: Expr

@dataclass(frozen=True)
class Seq:
    first: Cmd
    second: Cmd

@dataclass(frozen=True)
class If:
    cond: Formula
    then_branch: Cmd
    else_branch: Cmd

@dataclass(frozen=True)
class While:
    cond: Formula
    invariant: Formula
    body: Cmd
    variant: Optional[Expr] = None 

@dataclass(frozen=True)
class Assert:
    formula: Formula

@dataclass(frozen=True)
class Assume:
    formula: Formula

Cmd = Union[Skip, Assign, Seq, If, While, Assert, Assume]

# Программа целиком
@dataclass(frozen=True)
class Program:
    requires: Formula                  # предусловие
    ensures: Formula                   # постусловие
    body: Cmd
    name: str = "main"
    
    def __str__(self) -> str:
            return (
                f"// {self.name}\n"
                f"requires {self.requires}\n"
                f"ensures {self.ensures}\n"
                f"{self.body}"
            )