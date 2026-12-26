# Contributing to Adversarial Lobe Market

Thank you for contributing to `lobe-market`! This framework is intentionally **zero-dependency** (Python 3.11+ standard library only) and **strictly deterministic** — no LLM-as-judge, no mutable test boundaries.

## Core Invariants (Never Break These)

1. **Frozen boundary integrity:** Every domain must ship a `FROZEN.sha256` manifest covering its tests, anti-gaming guard, scorer, and evaluation dataset. Any proposal that alters `FROZEN.sha256` or any hashed file must be rejected at Gate 1.
2. **Zero external runtime dependencies:** `lobe_market/` must run on Python 3.11+ stdlib only. Dev tools (`pytest`, `ruff`) belong exclusively under `[project.optional-dependencies].dev`.
3. **Typed wire discipline:** All messages between runner and lobes must serialize through the immutable dataclasses in `lobe_market/schema.py` (see `docs/WIRE_SPEC.md`).
4. **Phase 2 Meta-Lobe safety floor:** `PolicyPatch` updates may only touch allowlisted policy keys and may never weaken frozen boundaries, verifier commands, or `memory_watchdog_min_free_mb < 2048`.

## Adding a New Deterministic Domain

1. Create a folder under `examples/<your-domain>/` containing:
   - `domain.json` (declaring `name`, `target_files`, `frozen_manifest`, `test_cmd`, `guard_cmd`, `score_cmd`, `score_regex`, `metric_name`)
   - One or more mutable target file(s)
   - Contract unit tests, an anti-gaming guard script, and a deterministic scalar scorer (lower is better)
   - `FROZEN.sha256` generated via `sha256sum` over all frozen files (including `domain.json`)
2. Verify with:
   ```bash
   python3 -m lobe_market.cli verify --repo examples/<your-domain>
   ```
3. Add a test in `tests/` covering baseline pass, valid score improvement, frozen tamper rejection, and guard rejection.

## Local Checks Before Opening a PR

```bash
ruff check .
pytest -v
python3 benchmarks/run_benchmark.py --quick
```
