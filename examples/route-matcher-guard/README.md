# route-matcher-guard

Deterministic HTTP route specificity, method normalization, and priority dispatch domain (Python stdlib, zero external deps).

## Objective
Minimize `routing_loss` on `eval/dataset.jsonl` by evolving `router.py` (`match_route(method, path, routes)`) while passing:
1. Frozen SHA-256 boundary check (`FROZEN.sha256`)
2. Frozen contract tests (`test_router.py`)
3. Frozen AST anti-gaming guard (`eval/guard.py`)
4. Frozen deterministic scorer (`eval/score.py`)

## Verify
```bash
lobe-market verify --repo examples/route-matcher-guard
```
