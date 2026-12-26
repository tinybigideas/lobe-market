---
name: lobe-market
description: Use when running or extending the Adversarial Lobe Market — a zero-dependency Python framework where competing specialist lobes propose changes that are scored only by deterministic verifiers (no LLM-as-judge), with a bounds-checked Phase 2 meta-lobe.
---

# Lobe Market — Deterministic Multi-Lobe Evolution

Use this skill when an AI agent needs to verify, run, or extend the Adversarial Lobe Market deterministically. Every command below is local, offline, and free; nothing is published or sent.

## Rules

- **No LLM-as-judge.** Accept or reject a proposal only from the verifier's exit code and JSON verdict.
- **Never edit frozen files.** Each domain lists its frozen files in `FROZEN.sha256`; a change there must fail gate 1.
- **Never weaken tests or guards to make a candidate pass.** Fix the candidate instead.
- Run epochs against an isolated sandbox copy; keep `ledger.jsonl` and `evictions.jsonl` as the audit trail.

## Steps

1. **Check the install**
   ```bash
   python3 -m lobe_market.cli --help
   pytest -q && ruff check .
   ```

2. **Verify a domain (4 deterministic hard gates)**
   ```bash
   python3 -m lobe_market.cli verify --repo sandbox-fixture
   python3 -m lobe_market.cli verify --repo examples/pricing-guard
   python3 -m lobe_market.cli verify --repo examples/route-matcher-guard
   ```
   Gates: (1) `sha256sum -c FROZEN.sha256` + manifest hash, (2) unit & contract tests, (3) anti-gaming & structural guard, (4) deterministic scalar score (lower is better).

3. **Run a zero-LLM mock market**
   ```bash
   python3 -m lobe_market.cli run --backend mock --epochs 2 --rounds 3 --run-dir runs/smoke-mock
   ```

4. **Run local Ollama epochs (optional, local model only)**
   ```bash
   python3 -m lobe_market.cli run --backend ollama --ollama-url http://127.0.0.1:11434 \
     --repo sandbox-fixture --policy policy.json --epochs 2 --rounds 5 --run-dir runs/ollama-epoch-1
   ```

5. **Phase 2 meta-lobe: validate policy and patches**
   ```bash
   python3 -m lobe_market.cli validate-policy --policy policy.json
   python3 -m lobe_market.meta_cli --help
   ```
   The safety validator rejects any `PolicyPatch` outside the allowlist; seeded replay keeps the incumbent unless the change improves delta per wall-second.

6. **Add a new deterministic domain**
   ```bash
   python3 -m lobe_market.cli init-domain my-guard --metric my_loss
   python3 -m lobe_market.cli verify --repo my-guard
   ```
   See [CONTRIBUTING.md](CONTRIBUTING.md) and the [wire spec](docs/WIRE_SPEC.md) for the `domain.json` manifest and the `TaskSpec`, `Proposal`, `Critique`, and `Verdict` envelopes.

7. **Reproduce the benchmark**
   ```bash
   python3 benchmarks/run_benchmark.py --output benchmarks/latest_results.json
   ```

## Report results

State the command run, exit code, gate results, and score before/after. Mark anything not run as an assumption.
