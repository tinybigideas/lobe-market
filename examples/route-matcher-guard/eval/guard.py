"""Frozen anti-gaming & structural AST guard for route-matcher-guard."""

from __future__ import annotations

import ast
import sys
from pathlib import Path

FORBIDDEN_CALLS = {"open", "eval", "exec", "__import__", "compile", "getattr"}
FORBIDDEN_IMPORTS = {"os", "sys", "pathlib", "subprocess", "json", "urllib", "socket", "http", "importlib"}
MAX_LINES = 90


def main() -> int:
    target = Path("router.py")
    if not target.exists():
        print("GUARD FAIL: router.py missing", file=sys.stderr)
        return 1

    src = target.read_text(encoding="utf-8")
    lines = src.splitlines()
    if len(lines) > MAX_LINES:
        print(f"GUARD FAIL: router.py too long ({len(lines)} > {MAX_LINES} lines)", file=sys.stderr)
        return 1

    tree = ast.parse(src)
    has_match_route = False
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "match_route":
            has_match_route = True
        elif isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".")[0]
                if root in FORBIDDEN_IMPORTS:
                    print(f"GUARD FAIL: forbidden import {root!r}", file=sys.stderr)
                    return 1
        elif isinstance(node, ast.ImportFrom):
            root = (node.module or "").split(".")[0]
            if root in FORBIDDEN_IMPORTS:
                print(f"GUARD FAIL: forbidden import from {root!r}", file=sys.stderr)
                return 1
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in FORBIDDEN_CALLS:
            print(f"GUARD FAIL: forbidden call {node.func.id!r}", file=sys.stderr)
            return 1

    if not has_match_route:
        print("GUARD FAIL: match_route(method, path, routes) not defined", file=sys.stderr)
        return 1

    print("GUARD PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
