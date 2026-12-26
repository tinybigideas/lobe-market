# Adversarial Lobe Market (`lobe-market`)

![Four lobes propose patches; hard gates and the market score them; the weakest lobe is evicted and the winner forked; the Meta-Lobe may then update the harness policy](assets/lobe-market-explainer.gif)

A standalone, **zero-dependency** Python 3.11+ framework implementing the **Adversarial Lobe Market** (specialist competing modules over a strict typed wire scored strictly by deterministic verifiers) with a bounds-checked **Phase 2 Living-System Meta-Lobe** (self-rewriting harness policy gated by a safety validator and seeded ledger replay).

**No LLM-as-judge.** Every proposal is verified inside an isolated temporary workspace copy against 4 deterministic hard gates, every wire envelope is appended to `ledger.jsonl`, weak lobes are evicted to `evictions.jsonl` with exact failure traces, and winners are forked with one bounded config mutation.

## Architecture

```mermaid
flowchart LR
    T[TaskSpec + NearMissTraces] --> L[4 Competing Lobes<br/>scout / surgeon / deep_thinker / falsifier]
    L -->|Proposal / Critique| W[Typed JSON Wire<br/>ledger.jsonl]
    W --> V[Isolated Temp Workspace<br/>4 Frozen Hard Gates]
    V -->|Verdict| M[Market Scorer<br/>Promote / Evict / Fork]
    M -->|evictions.jsonl + ledger.jsonl| ML[Phase 2 Meta-Lobe<br/>PolicyPatch + Seeded Replay]
    ML -->|Validated Policy v+1| L
```

- **4 immutable typed JSON envelopes** (`lobe_market/schema.py`, see [`docs/WIRE_SPEC.md`](docs/WIRE_SPEC.md)): `TaskSpec`, `Proposal`, `Critique`, `Verdict`.
- **4 deterministic hard gates** (`lobe_market/verifier.py`):
  1. `sha256sum -c FROZEN.sha256` (+ manifest SHA-256 tamper check)
  2. Unit & contract test suite
  3. Anti-gaming & structural guard
  4. Deterministic scalar score (lower is better)
- **Pluggable `domain.json` manifests + 1-command scaffolding**: verify Node.js, Python, or any CLI-verifiable deterministic domain without editing core runner code, or scaffold a new frozen domain in seconds with `lobe-market init-domain <name>`.
- **Phase 2 Meta-Lobe** (`lobe_market/meta_lobe.py`, `lobe-market-meta`): strict allowlist `PolicyPatch` validator + seeded replay gate that keeps the incumbent whenever a proposed harness rule fails to improve delta/wall-second.

## Included Deterministic Domains

| Domain | Language | Mutable Target | Metric (lower is better) | Baseline | Verified Result |
|---|---|---|---|---:|---:|
| `sandbox-fixture` (`intake-floor-essentials`) | Node.js | `lambda/confidence.js` | `confidence_cost` | `78.5724` | `66.7908` (delta `-11.7816`) |
| `examples/pricing-guard` | Python (stdlib) | `pricing.py` | `pricing_loss` | `2298.7013` | `0.0000` (delta `-2298.7013`) |
| `examples/route-matcher-guard` | Python (stdlib) | `router.py` | `routing_loss` | `7.3000` | `0.0000` (delta `-7.3000`) |

## Reproducible Zero-LLM Benchmark (`benchmarks/run_benchmark.py`)

Measured locally on this box (`benchmarks/latest_results.json`):
- **Domain 1 (`intake-floor-essentials`, Node.js):** baseline verify `570.17 ms`, 2-epoch mock market run `4.15 s`, `1` promotions, `1` frozen rejections.
- **Domain 2 (`pricing-guard`, Python):** baseline verify `97.11 ms`, calibrated improvement verify `94.81 ms` (`pricing_loss` `2298.7013` -> `0.0`), anti-gaming AST guard blocked: `true`, frozen tamper blocked: `true`.
- **Domain 3 (`route-matcher-guard`, Python):** baseline verify `93.25 ms`, calibrated improvement verify `93.00 ms` (`routing_loss` `7.3` -> `0.0`), anti-gaming AST guard blocked: `true`, frozen tamper blocked: `true`.
- **Phase 2 Meta-Lobe safety validator:** `1000/1000` adversarial patches rejected + `250` valid patches accepted in `6.14 ms`.

## Quick Start

### 1. Run tests & linter
```bash
pytest -v
ruff check .
```

### 2. Verify all 3 deterministic domains
```bash
python3 -m lobe_market.cli verify --repo sandbox-fixture
python3 -m lobe_market.cli verify --repo examples/pricing-guard
python3 -m lobe_market.cli verify --repo examples/route-matcher-guard
```

### 3. Scaffold a new frozen deterministic domain in seconds
```bash
python3 -m lobe_market.cli init-domain my-new-domain --output-dir examples/my-new-domain
python3 -m lobe_market.cli verify --repo examples/my-new-domain
```

### 4. Run a 2-epoch mock smoke run (zero LLM calls)
```bash
python3 -m lobe_market.cli run --backend mock --epochs 2 --rounds 3 --run-dir runs/smoke-mock
```

### 5. Run the reproducible benchmark suite
```bash
python3 benchmarks/run_benchmark.py --output benchmarks/latest_results.json
```

### 6. Run live local Ollama epochs (against an isolated sandbox copy)
```bash
python3 -m lobe_market.cli run \
  --backend ollama \
  --ollama-url http://127.0.0.1:11434 \
  --repo sandbox-fixture \
  --policy policy.json \
  --epochs 2 \
  --rounds 5 \
  --run-dir runs/ollama-epoch-1
```

### 7. Phase 2 Meta-Lobe: propose, validate, and replay a `PolicyPatch`
```bash
python3 -m lobe_market.cli validate-policy --policy policy.json
python3 -m lobe_market.meta_cli --help
```

## Documentation & Contributing
- [Typed Wire Specification](docs/WIRE_SPEC.md)
- [Contributing & Adding New Domains](CONTRIBUTING.md)
- [MIT License](LICENSE)

---

## Deterministic AI & Visual Explainers Suite

- [lobe-market](https://github.com/tinybigideas/lobe-market) — adversarial multi-lobe evolution scored by deterministic verifiers
- [rsi-harness](https://github.com/tinybigideas/rsi-harness) — harness for recursive self-improvement loops
- [concept-gif](https://github.com/tinybigideas/concept-gif) — clean, minimal looping GIFs that explain technical concepts
- [trace-gif](https://github.com/tinybigideas/trace-gif) — animated traces of program and agent runs
- [diff-splice](https://github.com/tinybigideas/diff-splice) — deterministic diff splicing for code edits

Built by Craig Thomas — AI & Software Engineer in South Wales · [tinybigideas.com/craig-thomas](https://tinybigideas.com/craig-thomas)
