"""Frozen deterministic scorer for pricing-guard domain (lower pricing_loss is better)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from pricing import quote_job


def main() -> int:
    dataset_path = Path("eval/dataset.jsonl")
    rows = [json.loads(line) for line in dataset_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    total_loss = 0.0
    for row in rows:
        quote = float(quote_job(row["job"]))
        actual = float(row["actual_cost"])
        if quote < actual:
            # Under-quoting hurts margin 2.0x per GBP
            total_loss += 2.0 * (actual - quote)
        else:
            # Over-quoting risks conversion 0.65x per GBP
            total_loss += 0.65 * (quote - actual)
    mean_loss = total_loss / len(rows)
    print(f"pricing_loss {mean_loss:.4f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
