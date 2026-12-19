from __future__ import annotations

import argparse
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from verifier.ast import Var, Const, BinOp, UnaryOp, Not, And, Or, Implies, Forall, Exists
from verifier.ast.nodes import Seq, If, While
from verifier.parser import parse, ParseError
from verifier.parser.parser import tokenize
from verifier.vc import generate_vcs

STATIC = Path(__file__).parent / "static"
LOCK = threading.Lock()
EXAMPLES = [
    {"name": "Увеличение числа", "file": "increment.imp", "source": """requires x >= 0
ensures result > x
{
    result := x + 1
}"""},
    {"name": "Ошибка в постусловии", "file": "broken.imp", "source": """requires x >= 0
ensures result > x
{
    result := x - 1
}"""},
    {"name": "Цикл обратного отсчёта", "file": "countdown.imp", "source": """requires x >= 0
ensures result = 0
{
    n := x;
    while n > 0 do {
        invariant n >= 0
    } {
        n := n - 1
    };
    result := n
}"""},
    {"name": "Ошибка в инварианте", "file": "invariant.imp", "source": """requires x >= 0
ensures result = 0
{
    n := x;
    while n > 0 do {
        invariant n > 0
    } {
        n := n - 1
    };
    result := n
}"""},
]


# The team library contains one program per .imp file.
EXAMPLE_DIR = Path(__file__).resolve().parents[2] / "examples"
for filename, title in (
    ("gcd.imp", "НОД"),
    ("gcd_broken.imp", "НОД · ошибка"),
    ("derivative.imp", "Производная"),
    ("derivative_broken.imp", "Производная · ошибка"),
    ("simplify.imp", "Сокращение дроби"),
    ("simplify_broken.imp", "Сокращение дроби · ошибка"),
):
    path = EXAMPLE_DIR / filename
    if path.is_file():
        EXAMPLES.append({"name": title, "file": filename, "source": path.read_text(encoding="utf-8")})


def formula_text(node):
    if isinstance(node, Var):
        return node.name
    if isinstance(node, Const):
        return str(node.value).lower()
    if isinstance(node, BinOp):
        return f"({formula_text(node.left)} {node.op} {formula_text(node.right)})"
    if isinstance(node, UnaryOp):
        return f"{node.op}{formula_text(node.expr)}"
    if isinstance(node, Not):
        return f"¬{formula_text(node.formula)}"
    for cls, symbol in ((And, "∧"), (Or, "∨"), (Implies, "→")):
        if isinstance(node, cls):
            return f"({formula_text(node.left)} {symbol} {formula_text(node.right)})"
    if isinstance(node, (Forall, Exists)):
        return f"{'∀' if isinstance(node, Forall) else '∃'}{node.var}. {formula_text(node.body)}"
    return str(node)


def source_locations(program, source):
    """Match structural VC paths to the corresponding lexical while tokens."""
    tokens = tokenize(source)
    loops = iter(t.line for t in tokens if t.type == "WHILE")
    ensures = next((t.line for t in tokens if t.type == "ENSURES"), 1)
    locations = {"program": ensures}
    def walk(cmd, path):
        if isinstance(cmd, Seq):
            walk(cmd.first, path + ".first")
            walk(cmd.second, path + ".second")
        elif isinstance(cmd, If):
            walk(cmd.then_branch, path + ".then")
            walk(cmd.else_branch, path + ".else")
        elif isinstance(cmd, While):
            locations[path] = next(loops, None)
            walk(cmd.body, path + ".while_body")
    walk(program.body, "program")
    return locations


def run_verification(source, solver_name):
    if not isinstance(source, str) or not source.strip() or len(source) > 40000:
        raise ValueError("Введите программу длиной до 40 000 символов.")
    if solver_name not in ("z3", "prop"):
        raise ValueError("Неизвестный решатель.")
    program = parse(source)
    vcs = generate_vcs(program)
    locations = source_locations(program, source)
    if solver_name == "z3":
        from verifier.solver import Z3Solver
        solver = Z3Solver(timeout_ms=1500, retry_on_timeout=False)
    else:
        from verifier.solver import PropSolver
        solver = PropSolver()
    conditions = []

    for vc in vcs:
        verdict = solver.solve([vc])
        conditions.append({
            "name": vc.name, "status": verdict.status,
            "formula": formula_text(vc.formula),
            "line": locations.get(vc.location),
            "reason": verdict.reason,
            "model": {k: str(v).lower() if isinstance(v, bool) else str(v)
                      for k, v in (verdict.model or {}).items()},
        })
    failed = next((c for c in conditions if c["status"] == "failed" and c["name"].startswith("loop_preserve")),None)
    if failed is None:failed = next((c for c in conditions
         if c["status"] == "failed"
         and c["name"].startswith("loop_init")),None)
    if failed is None: failed = next((c for c in conditions if c["status"] == "failed"),None)
    unknown = next((c for c in conditions if c["status"] == "unknown"),None)
    status = "failed" if failed else "unknown" if unknown else "proved"
    return {"status": status, "conditions": conditions,
            "focus": (failed or unknown or {}).get("line"),
            "model": (failed or {}).get("model", {}),
            "reason": (unknown or {}).get("reason")}


class Handler(BaseHTTPRequestHandler):
    def send_data(self, code, data, content_type="application/json; charset=utf-8"):
        if not isinstance(data, bytes):
            data = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/api/examples":
            return self.send_data(200, EXAMPLES)
        files = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
                 "/style.css": ("style.css", "text/css")}
        if path not in files:
            return self.send_data(404, {"error": "Страница не найдена."})
        name, mime = files[path]
        self.send_data(200, (STATIC / name).read_bytes(), mime + "; charset=utf-8")

    def do_POST(self):
        if urlparse(self.path).path != "/api/verify":
            return self.send_data(404, {"error": "Запрос не найден."})
        try:
            size = int(self.headers.get("Content-Length", 0))
            if not 0 < size <= 180000:
                raise ValueError("Слишком большой или пустой запрос.")
            payload = json.loads(self.rfile.read(size))

            with LOCK:
                result = run_verification(payload.get("source"), payload.get("solver", "z3"))
            self.send_data(200, result)
        except ParseError as exc:
            self.send_data(400, {"error": exc.message, "line": exc.line, "column": exc.column})
        except (ValueError, TypeError, KeyError) as exc:
            self.send_data(400, {"error": str(exc)})
        except ImportError:
            self.send_data(503, {"error": "Установите зависимости командой python3 -m pip install -r requirements-ui.txt"})
        except Exception as exc:
            self.send_data(500, {"error": f"Ошибка верификатора: {exc}"})


def main():
    parser = argparse.ArgumentParser(description="Program Verifier — локальный веб-интерфейс")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    print(f"Откройте http://127.0.0.1:{args.port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
