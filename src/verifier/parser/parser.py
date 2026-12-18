import re
from typing import List, NamedTuple
from verifier.ast import (
    Program, Cmd, Skip, Assign, Seq, If, While, Assert, Assume,
    Formula, Expr, Var, Const, BinOp, UnaryOp, Not, And, Or, Implies, Forall, Exists
)


class ParseError(Exception):
    def __init__(self, message: str, line: int, column: int):
        super().__init__(f"{message} at line {line}, column {column}")
        self.message = message
        self.line = line
        self.column = column


class Token(NamedTuple):
    type: str
    value: str
    line: int
    col: int


# --- Лексер ---
TOKEN_REGEX = [
    ('WHITESPACE', r'[ \t\r\n]+'),
    ('INT', r'\d+'),
    ('ID', r'[a-zA-Z_][a-zA-Z0-9_]*'),
    ('ASSIGN', r':='),
    ('NE', r'!='),
    ('IMPLIES', r'->|=>'),
    ('LE', r'<='),
    ('GE', r'>='),
    ('EQ', r'==|='),
    ('LT', r'<'),
    ('GT', r'>'),
    ('PLUS', r'\+'),
    ('MINUS', r'-'),
    ('MUL', r'\*'),
    ('AND', r'/\\|&&|∧'),
    ('OR', r'\\/|\|\||∨'),
    ('DIV', r'/'),
    ('MOD', r'%'),
    ('NOT', r'!|¬'),
    ('LPAREN', r'\('),
    ('RPAREN', r'\)'),
    ('LBRACE', r'\{'),
    ('RBRACE', r'\}'),
    ('SEMICOLON', r';'),
    ('DOT', r'\.'),
]

KEYWORDS = {
    'requires', 'ensures', 'invariant', 'variant', 'skip', 'if', 'then', 'else',
    'while', 'do', 'assert', 'assume', 'true', 'false', 'forall', 'exists',
    'and', 'or', 'not'  # Слова для логики
}


def tokenize(text: str) -> List[Token]:
    tokens = []
    line, col = 1, 1
    pos = 0
    while pos < len(text):
        match = None
        for token_type, regex in TOKEN_REGEX:
            pattern = re.compile(regex)
            match = pattern.match(text, pos)
            if match:
                value = match.group(0)
                if token_type != 'WHITESPACE':
                    if token_type == 'ID' and value in KEYWORDS:
                        tokens.append(Token(value.upper(), value, line, col))
                    else:
                        tokens.append(Token(token_type, value, line, col))

                # Обновление позиции
                newlines = value.count('\n')
                if newlines > 0:
                    line += newlines
                    col = len(value) - value.rfind('\n')
                else:
                    col += len(value)

                pos = match.end()
                break
        if not match:
            raise ParseError(f"Unexpected character '{text[pos]}'", line, col)

    tokens.append(Token('EOF', '', line, col))
    return tokens


# --- Парсер ---
class Parser:
    def __init__(self, tokens: List[Token]):
        self.tokens = tokens
        self.pos = 0

    def peek(self) -> Token:
        return self.tokens[self.pos]

    def consume(self, expected_type: str) -> Token:
        token = self.peek()
        if token.type == expected_type:
            self.pos += 1
            return token
        raise ParseError(f"Expected {expected_type}, got '{token.value}'", token.line, token.col)

    def parse_program(self) -> Program:
        self.consume('REQUIRES')
        req = self.parse_formula()
        self.consume('ENSURES')
        ens = self.parse_formula()
        body = self.parse_cmd()
        self.consume('EOF')
        return Program(requires=req, ensures=ens, body=body)

    def parse_cmd(self) -> Cmd:
        if self.peek().type == 'LBRACE':
            self.consume('LBRACE')
            cmd = self.parse_cmd_seq()
            self.consume('RBRACE')
            return cmd
        return self.parse_cmd_seq()

    def parse_cmd_seq(self) -> Cmd:
        cmd = self.parse_basic_cmd()
        if self.peek().type == 'SEMICOLON':
            self.consume('SEMICOLON')
            return Seq(cmd, self.parse_cmd_seq())
        return cmd

    def parse_basic_cmd(self) -> Cmd:
        token = self.peek()
        if token.type == 'SKIP':
            self.consume('SKIP')
            return Skip()
        elif token.type == 'ASSERT':
            self.consume('ASSERT')
            return Assert(self.parse_formula())
        elif token.type == 'ASSUME':
            self.consume('ASSUME')
            return Assume(self.parse_formula())
        elif token.type == 'IF':
            self.consume('IF')
            cond = self.parse_formula()
            self.consume('THEN')
            then_cmd = self.parse_cmd()
            self.consume('ELSE')
            else_cmd = self.parse_cmd()
            return If(cond, then_cmd, else_cmd)
        elif token.type == 'WHILE':
            self.consume('WHILE')
            cond = self.parse_formula()
            self.consume('DO')
            self.consume('LBRACE')
            self.consume('INVARIANT')
            inv = self.parse_formula()

            variant = None
            if self.peek().type == 'SEMICOLON':
                self.consume('SEMICOLON')
                if self.peek().type == 'VARIANT':
                    self.consume('VARIANT')
                    variant = self.parse_expr()

            self.consume('RBRACE')
            body = self.parse_cmd()
            return While(cond, inv, body, variant)
        elif token.type == 'ID':
            var_name = self.consume('ID').value
            self.consume('ASSIGN')
            expr = self.parse_expr()
            return Assign(var_name, expr)
        else:
            raise ParseError(f"Unexpected token in command: '{token.value}'", token.line, token.col)

    # --- Парсинг логики (Приоритет: Implies -> Or -> And -> Not -> Atom) ---
    def parse_formula(self) -> Formula:
        return self.parse_implies()

    def parse_implies(self) -> Formula:
        left = self.parse_or()
        if self.peek().type == 'IMPLIES':
            self.consume('IMPLIES')
            right = self.parse_implies()
            return Implies(left, right)
        return left

    def parse_or(self) -> Formula:
        left = self.parse_and()
        while self.peek().type == 'OR':
            self.consume('OR')
            right = self.parse_and()
            left = Or(left, right)
        return left

    def parse_and(self) -> Formula:
        left = self.parse_not()
        while self.peek().type == 'AND':
            self.consume('AND')
            right = self.parse_not()
            left = And(left, right)
        return left

    def parse_not(self) -> Formula:
        if self.peek().type == 'NOT':
            self.consume('NOT')
            return Not(self.parse_not())
        return self.parse_atom_formula()

    def parse_atom_formula(self) -> Formula:
        token = self.peek()
        if token.type in ('TRUE', 'FALSE'):
            self.consume(token.type)
            return Const(token.type == 'TRUE')
        elif token.type in ('FORALL', 'EXISTS'):
            quant = self.consume(token.type).type
            var = self.consume('ID').value
            self.consume('DOT')
            body = self.parse_formula()
            return Forall(var, body) if quant == 'FORALL' else Exists(var, body)
        elif token.type == 'LPAREN':
            self.consume('LPAREN')
            f = self.parse_formula()
            self.consume('RPAREN')
            return f
        else:
            # Сначала парсим левую часть как выражение (арифметику)
            left = self.parse_expr()
            # Проверяем, есть ли оператор сравнения
            if self.peek().type in ('EQ', 'NE', 'LT', 'LE', 'GT', 'GE'):
                op = self.consume(self.peek().type).value
                # Парсим правую часть как выражение
                right = self.parse_expr()
                return BinOp(op, left, right)
            # Если сравнения нет, возвращаем как есть (булева переменная или константа)
            return left

    # --- Парсинг выражений (Арифметика) ---
    def parse_expr(self) -> Expr:
        left = self.parse_term()
        while self.peek().type in ('PLUS', 'MINUS'):
            op = self.consume(self.peek().type).value
            right = self.parse_term()
            left = BinOp(op, left, right)
        return left

    def parse_term(self) -> Expr:
        left = self.parse_factor()
        while self.peek().type in ('MUL', 'DIV', 'MOD'):
            op = self.consume(self.peek().type).value
            right = self.parse_factor()
            left = BinOp(op, left, right)
        return left

    def parse_factor(self) -> Expr:
        token = self.peek()
        if token.type in ('TRUE', 'FALSE'):
            self.consume(token.type)
            return Const(token.type == 'TRUE')
        if token.type == 'INT':
            self.consume('INT')
            return Const(int(token.value))
        elif token.type == 'ID':
            self.consume('ID')
            return Var(token.value)
        elif token.type == 'LPAREN':
            self.consume('LPAREN')
            expr = self.parse_expr()
            self.consume('RPAREN')
            return expr
        elif token.type == 'MINUS':
            self.consume('MINUS')
            return UnaryOp('-', self.parse_factor())
        raise ParseError(f"Unexpected token in expression: '{token.value}'", token.line, token.col)


def parse(source: str) -> Program:
    tokens = tokenize(source)
    parser = Parser(tokens)
    return parser.parse_program()