# Интерфейсы модулей

Этот документ является **единым источником правды** по контрактам между всеми модулями проекта.
Цель файла — чтобы разные роли могли разрабатывать свои части параллельно и потом стыковать их без сюрпризов.

## Правила работы с этим файлом:
1. Перед добавлением нового публичного типа, класса или функции — сначала описать их в этом файле.
2. Если нужно изменить уже существующий контракт — только через согласование.
3. После подтверждения изменения — обновить этот файл, и только потом менять код.

## Любые изменения только через обсуждение.


## 1. Вердикт (результат работы верификатора)

```python
from dataclasses import dataclass
from typing import Any, Literal

@dataclass
class Verdict:
    status: Literal["proved", "failed", "unknown"]
    model: dict[str, Any] | None = None      # только при status == "failed"
    reason: str | None = None                # только при status == "unknown"
    failed_vcs: list[str] | None = None      # опционально: какие VC упали
```
Расшифровка статусов:
- proved — все Verification Conditions общезначимы (решатель вернул unsat)
- failed — найден контрпример (конкретные значения переменных лежат в model)
- unknown — решатель не смог дать ответ (часто из-за нелинейной арифметики)

## 2. Abstract Syntax Tree (verifier.ast)Основные типы:
Expr — выражения
Formula — логические формулы
Cmd — команды языка
Program — программа целиком (requires, ensures, body)
Подробные определения находятся в src/verifier/ast/nodes.py.

## 3. Парсер (verifier.parser)
```python
def parse(source: str) -> Program:
    ...

class ParseError(Exception):
    def __init__(self, message: str, line: int, column: int): ...
```

## 4. Weakest Precondition (verifier.wp)
```Python
def substitute(formula: Formula, var: str, expr: Expr) -> Formula:
    """Корректная подстановка с обработкой захвата переменных."""

def wp(command: Cmd, post: Formula) -> Formula:
    """
    Вычисляет weakest precondition.
    Для while возвращает инвариант (приближённый wp).
    """
```

## 5. Генерация Verification Conditions (verifier.vc)
```Python
@dataclass(frozen=True)
class VC:
    name: str
    formula: Formula
    location: Optional[str] = None

def generate_vcs(program: Program) -> List[VC]:
    """
    Генерирует все VC:
    - requires → wp(body, ensures)
    - для каждого while: I ∧ ¬b → Q
    - для каждого while: I ∧ b → wp(body, I)
    - условия от assert
    """
```

## 6 Решатели (verifier.solver)
```Python
class Solver(ABC):
    def solve(self, vcs: List[VC]) -> Verdict:
        ...Реализации:
Z3Solver — основная (Роль 5)
PropSolver — пропозициональный решатель (Роль 6)
```

## 7 Pipeline
```Python
def verify(source: str, solver: Solver) -> Verdict:
    """
    Полный путь:
    parse → generate_vcs → solver.solve
    """
```