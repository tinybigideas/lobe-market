# Lobe Market — Public Launch Checklist (LOCAL DRAFT)

> **STATUS: DRAFT — AWAITING CRAIG APPROVAL.** Nothing here authorises a push, a public repo, or any post. No push has been made from this branch.

Branch: `feat/public-release-v0.2` (local only). Version: `0.2.0`, MIT.

## 1. One-command preflight

```bash
python3 scripts/release_check.py            # requires a clean git status
python3 scripts/release_check.py --allow-dirty   # for CI / local testing with uncommitted work
```

It checks, and exits non-zero if any fail:

| # | Check | What it verifies |
|---|---|---|
| 1 | Frozen manifests | `FROZEN.sha256` integrity for all 3 domains: `sandbox-fixture`, `examples/pricing-guard`, `examples/route-matcher-guard` |
| 2 | `pyproject.toml` metadata | name `lobe-market`, version present, MIT licence, `requires-python = ">=3.11"`, zero runtime dependencies, `lobe-market` + `lobe-market-meta` scripts, README declared |
| 3 | `LICENSE` | MIT licence file present with MIT text |
| 4 | `CHANGELOG.md` | Present and includes an entry for the current `pyproject.toml` version (`0.2.0`) |
| 5 | `ruff check .` | 0 errors |
| 6 | `pytest -v` | 100% pass |
| 7 | `git status` | clean working tree (skipped as a failure only with `--allow-dirty`) |

## 2. Supporting artefacts

- Changelog: `CHANGELOG.md` (`0.2.0` + `0.1.0`).
- Benchmark explorer (self-contained, zero CDN): `docs/benchmark_explorer.html`, regenerated with `python3 benchmarks/render_report.py`.
- Benchmark data: `benchmarks/latest_results.json` (local box measurements, not independent benchmarks).
- Contributor scaffolding: `lobe-market init-domain <name>`.
- CI workflow: `.github/workflows/ci.yml` (verifies all 3 deterministic domains + `scripts/release_check.py --allow-dirty --skip-tests`).

## 3. Refreshed Launch Copy Pack (DRAFT)

- **Refreshed copy pack:** `docs/LAUNCH_COPY_DRAFT.md` (Show HN, r/LocalLLaMA, r/Python, LinkedIn, 4-post X thread — updated for all 3 domains, `init-domain`, `benchmark_explorer.html`, `release_check.py`, `CHANGELOG.md`, and `SKILL.md`, badged `DRAFT — AWAITING CRAIG APPROVAL`).
- **Source attribution (D489):** Refreshed from RAS's original W2.1 drafts in `/workspace/team/overnight/2026-12-26/ras_sprint_10h.md` (written against commit `a55335a` with 2 domains).
- `https://github.com/tinybigideas/lobe-market` returned HTTP 404 on 25 Dec 2026, so the repo is not public yet; do not post before that URL returns 200 and Craig approves.

## 4. Gates before launch (all need Craig)

- [ ] `python3 scripts/release_check.py` passes (7/7) on the exact commit to be published.
- [ ] Craig reviews `docs/LAUNCH_COPY_DRAFT.md` and `CHANGELOG.md`.
- [ ] Craig says yes to making the repo public and to the push.
- [ ] Craig approves each post's exact text. No bot posts anything.
