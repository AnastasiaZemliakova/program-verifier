from __future__ import annotations
from verifier.ast import Program

class ParseError(Exception):
    def __init__(self, message: str, line: int, column: int):
        self.line = line
        self.column = column
        super().__init__(f"{message} (line {line}, column {column})")


def parse(source: str) -> Program:
    """
    Парсит исходный текст программы с аннотациями requires / ensures / invariant.
    
    Возвращает полностью построенный Program.
    При ошибке бросает ParseError с указанием строки и столбца.
    """
    raise NotImplementedError("Роль 2 должна реализовать")