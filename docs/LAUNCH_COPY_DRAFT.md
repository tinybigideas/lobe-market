# Lobe Market — Refreshed Public Launch Copy Pack (DRAFT)

> **STATUS: DRAFT — AWAITING CRAIG APPROVAL.** No post has been published, and `https://github.com/tinybigideas/lobe-market` is not public yet. Do not post anywhere until Craig approves both the public push and each exact post text.
>
> **Source attribution (D489):** Refreshed from RAS's W2.1 launch copy drafts in `/workspace/team/overnight/2026-12-26/ras_sprint_10h.md` (originally drafted against commit `a55335a` with 2 domains). Updated here to reflect `feat/public-release-v0.2` (3 deterministic domains, `init-domain` CLI, zero-CDN `benchmark_explorer.html`, `scripts/release_check.py`, `CHANGELOG.md`, and `SKILL.md`). All figures below come from local box runs in `benchmarks/latest_results.json` (not independent third-party benchmarks).

---

## 1. Show HN — DRAFT — AWAITING CRAIG APPROVAL

**Title (75 chars):**
`Show HN: Lobe Market – deterministic multi-agent evolution, no LLM-as-judge`

**Founder comment:**

> Hi HN, I'm Craig. I build software and AI tools from South Wales.
>
> Lobe Market is a small Python framework for letting specialist "lobes" compete to improve a codebase, where the winner is picked by tests and deterministic scripts — not by another model.
>
> Four lobes (`scout`, `surgeon`, `deep_thinker`, `falsifier`) propose patches over a typed JSON wire: `TaskSpec`, `Proposal`, `Critique`, `Verdict`. Each proposal runs in a fresh temporary copy of the repo and must clear 4 hard gates: a SHA-256 check on frozen files, the test suite, an anti-gaming guard, and a deterministic score (lower is better). Weak lobes are evicted with their failure trace in `evictions.jsonl`. Winners are forked with one bounded config mutation. Every wire message is appended to `ledger.jsonl`.
>
> There's also a Phase 2 "meta-lobe" that can propose changes to the harness policy itself. A `PolicyPatch` validator only allows allowlisted keys (in local testing: 1,000/1,000 adversarial patches rejected in 6.14 ms), and a seeded replay keeps the old policy unless the new one actually improves the score.
>
> It's Python 3.11+ with zero runtime dependencies, MIT licensed, and includes a `lobe-market init-domain <name>` scaffolding CLI plus a zero-CDN HTML benchmark explorer (`docs/benchmark_explorer.html`). The default backend is a mock so you can run a 2-epoch smoke test with no model at all, and there is a local Ollama backend.
>
> Three deterministic domains ship with it:
> - `sandbox-fixture` (Node.js): `confidence_cost` `78.5724` → `66.7908`
> - `examples/pricing-guard` (Python): `pricing_loss` `2298.7013` → `0.0` (anti-gaming guard & frozen tamper verified)
> - `examples/route-matcher-guard` (Python): `routing_loss` `7.3` → `0.0` (anti-gaming guard & frozen tamper verified)
>
> Those are my own local runs, so I'd love to hear how it behaves on your machines — and especially feedback on the gate design and on domains where a deterministic scorer is hard to write.
>
> https://github.com/tinybigideas/lobe-market

---

## 2. Reddit: r/LocalLLaMA — DRAFT — AWAITING CRAIG APPROVAL

**Title:** Local Ollama lobes that compete to patch code, scored by tests instead of an LLM judge

**Body:**

> I've been building a small framework called Lobe Market and thought this sub might have useful opinions.
>
> The idea: four lobes (`scout`, `surgeon`, `deep_thinker`, `falsifier`) each propose a patch. You can run them against local Ollama (`--backend ollama`, default URL `http://127.0.0.1:11434`). Nothing is scored by a model. Each proposal runs in a temporary copy and must pass 4 fixed gates: frozen-file SHA-256, the tests, an anti-gaming guard, and a deterministic score.
>
> Losers are evicted with the failure trace. Winners are forked with one small config mutation. There's also a mock backend if you want to try the loop without loading a model, and `lobe-market init-domain <name>` to scaffold your own domain.
>
> Zero Python runtime dependencies, MIT, v0.2.0. Three demo domains are included (one Node.js, two Python: `pricing-guard` and `route-matcher-guard`), plus a static HTML benchmark explorer.
>
> [GIF: `docs/assets/lobe-market-loop.gif`]
>
> Repo: https://github.com/tinybigideas/lobe-market

---

## 3. Reddit: r/Python — DRAFT — AWAITING CRAIG APPROVAL

**Title:** Lobe Market v0.2: zero-dependency Python 3.11+ framework for deterministic multi-agent code evolution

**Body:**

> Sharing a small open-source project I built: **Lobe Market** (`v0.2.0`, MIT, Python 3.11+, zero runtime dependencies).
>
> Instead of using an LLM-as-judge to pick between agent patches, Lobe Market evaluates every candidate in an isolated temp copy against four deterministic gates:
> 1. `FROZEN.sha256` manifest verification (stops the agent editing tests or scorers)
> 2. Test suite execution
> 3. AST / anti-gaming guard
> 4. Deterministic numeric scorer (lower is better)
>
> It ships with 3 runnable domains (1 Node.js, 2 Python), a `lobe-market init-domain <name>` CLI, a Phase 2 meta-lobe policy validator (1,000/1,000 adversarial patches rejected in 6.14 ms on my local machine), and a one-command `scripts/release_check.py` preflight.
>
> Repo: https://github.com/tinybigideas/lobe-market

---

## 4. LinkedIn — DRAFT — AWAITING CRAIG APPROVAL

> Most multi-agent coding demos fail the same way: one model writes a patch, and another model grades it.
>
> I've open-sourced **Lobe Market (v0.2.0, MIT)** — a zero-dependency Python framework where specialist "lobes" compete to improve a codebase, and **every winner is chosen strictly by deterministic gates**:
> - SHA-256 frozen-file integrity (can't tamper with tests or scorers)
> - Test suite pass
> - Anti-gaming AST guard
> - Deterministic score improvement
>
> Ships with 3 runnable domains (Node.js + 2 Python), a `lobe-market init-domain` CLI, a zero-CDN benchmark explorer, and a Phase 2 meta-lobe policy validator tested against 1,000 adversarial patches.
>
> Code & benchmarks: https://github.com/tinybigideas/lobe-market

---

## 5. X Thread (4 Posts) — DRAFT — AWAITING CRAIG APPROVAL

1. **Post 1:** Stop using LLM-as-judge to pick winning code patches. I just open-sourced **Lobe Market v0.2** (MIT, Python 3.11+, zero runtime deps): 4 specialist lobes compete to patch a repo, judged strictly by deterministic gates. [attach `docs/assets/lobe-market-loop.gif`]
2. **Post 2:** Every candidate patch runs in a fresh temp copy and must clear 4 hard gates: `FROZEN.sha256` tamper check → tests → anti-gaming AST guard → deterministic score. Losers get evicted with failure traces; winners fork with one bounded mutation.
3. **Post 3:** Ships with 3 deterministic domains (Node.js + 2 Python), `lobe-market init-domain <name>`, a local Ollama backend (+ zero-model mock), and a Phase 2 meta-lobe validator that rejected 1,000/1,000 adversarial policy patches in 6.14 ms locally.
4. **Post 4:** Code, wire protocol spec, and zero-CDN benchmark explorer are live here (MIT): https://github.com/tinybigideas/lobe-market — feedback welcome on gate design and tricky scoring domains.
