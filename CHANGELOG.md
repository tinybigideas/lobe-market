# Changelog

All notable changes to `lobe-market` are documented in this file.
Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and Semantic Versioning.

## [0.2.0] - 2026-12-25 (LOCAL PRE-RELEASE — NOT YET PUBLISHED)

### Added
- Pluggable `DomainSpec` abstraction and typed wire protocol (`TaskSpec`, `Proposal`, `Critique`, `Verdict`) documented in `docs/WIRE_PROTOCOL.md`.
- Three deterministic domains with `FROZEN.sha256` tamper manifests, anti-gaming guards, and reproducible scoring:
  - `sandbox-fixture` (`intake-floor-essentials`, Node.js): baseline `78.5724` → `66.7908` (`-11.7816`).
  - `examples/pricing-guard` (Python): `pricing_loss` `2298.7013` → `0.0`, AST guard & frozen tamper verified.
  - `examples/route-matcher-guard` (Python): `routing_loss` `7.3` → `0.0`, AST guard & frozen tamper verified.
- Contributor scaffolding CLI: `lobe-market init-domain <name>` (`lobe_market/scaffold.py`).
- Phase 2 Meta-Lobe with strict `PolicyPatch` allowlist validator and seeded ledger replay (local benchmark: `1000/1000` adversarial patches rejected, `250` valid patches accepted in `6.14 ms`).
- Zero-CDN benchmark HTML explorer (`benchmarks/render_report.py` → `docs/benchmark_explorer.html`) and concept loop GIF (`docs/assets/lobe-market-loop.gif`).
- One-command release preflight (`scripts/release_check.py`), public launch checklist draft (`LAUNCH_CHECKLIST.md`), and refreshed launch copy draft pack (`docs/LAUNCH_COPY_DRAFT.md`).
- Agent `SKILL.md` and 5-repo suite footer linking `tinybigideas.com/craig-thomas`.
- MIT `LICENSE`, `pyproject.toml` (Python >=3.11, zero runtime dependencies), and GitHub Actions CI (`.github/workflows/ci.yml`) across Python 3.11–3.13.

## [0.1.0] - 2026-12-24

### Added
- Initial Adversarial Lobe Market proof of concept (`d37eff0`) with deterministic verifier, Phase 2 policy seam, mock & local Ollama backends, and Node.js TAP/spec test-name parser (`ba01ff6`).
