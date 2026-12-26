"""Frozen deterministic scorer for route-matcher-guard (lower routing_loss is better)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from router import match_route


def main() -> int:
    rows = [
        json.loads(line)
        for line in Path("eval/dataset.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    total_loss = 0.0
    for row in rows:
        got = match_route(row["method"], row["path"], row["routes"])
        exp_id = row["expected_id"]
        exp_params = row["expected_params"]
        if exp_id is None:
            if got is not None:
                # False positive route dispatch penalty
                total_loss += 15.0
            continue
        if got is None:
            # Missed valid route (404 regression) penalty
            total_loss += 12.0
            continue
        if got.get("id") != exp_id:
            # Wrong route precedence / specificity mismatch penalty
            total_loss += 10.0
        elif got.get("params") != exp_params:
            # Param extraction mismatch penalty
            total_loss += 4.0
    mean_loss = total_loss / len(rows)
    print(f"routing_loss {mean_loss:.4f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
