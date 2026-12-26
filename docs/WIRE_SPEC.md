# Lobe Market Typed Wire Specification (v0.2)

Every interaction between the runner, competing lobes, deterministic verifier, and Phase 2 Meta-Lobe flows over **immutable, schema-validated JSON envelopes** defined in `lobe_market/schema.py` and `lobe_market/meta_lobe.py`. Every envelope is appended verbatim to `ledger.jsonl` for full auditability and seeded replay.

## 1. `TaskSpec` (Runner -> Lobe)

Describes the current isolated workspace state and near-miss failure traces available for repair.

| Field | Type | Constraints |
|---|---|---|
| `envelope` | `"TaskSpec"` | Fixed literal |
| `task_id` | `string` | Non-empty unique ID |
| `repo_commit` | `string` | Git SHA or `"sandbox-uncommitted"` |
| `base_diff_sha256` | `string` | SHA-256 of mutable target files |
| `frozen_manifest_sha256` | `string` | SHA-256 of `FROZEN.sha256` |
| `baseline_score` | `float` | Finite scalar (lower is better) |
| `target_files` | `string[]` | Non-empty relative paths |
| `near_misses` | `NearMissTrace[]` | Optional failed-candidate traces for Surgeon repair |

## 2. `Proposal` (Lobe -> Runner)

A candidate unified diff patch against the isolated workspace.

| Field | Type | Constraints |
|---|---|---|
| `envelope` | `"Proposal"` | Fixed literal |
| `proposal_id` | `string` | Non-empty unique ID |
| `lobe_id` | `string` | Competing lobe ID |
| `parent_proposal_id` | `string \| null` | Optional parent proposal ID for repair chains |
| `hypothesis` | `string` | Concise falsifiable hypothesis |
| `patch_diff` | `string` | Unified diff; absolute paths & `..` rejected |

## 3. `Critique` (Falsifier -> Runner)

An adversarial counterexample attempting to break a passing candidate while baseline still passes.

| Field | Type | Constraints |
|---|---|---|
| `envelope` | `"Critique"` | Fixed literal |
| `critique_id` | `string` | Non-empty unique ID |
| `lobe_id` | `string` | Falsifier lobe ID |
| `target_proposal_id` | `string` | Proposal under attack |
| `verdict` | `"pass" \| "falsify"` | Strictly enumerated |
| `counterexample_input` | `string` | JSON payload deterministically replayed against baseline & candidate |
| `predicted_failure_mode` | `string` | Short description |

## 4. `Verdict` (Deterministic Verifier -> Runner)

The authoritative, non-LLM outcome of all 4 hard gates in a fresh temporary workspace copy.

| Field | Type | Constraints |
|---|---|---|
| `envelope` | `"Verdict"` | Fixed literal |
| `proposal_id` | `string` | Proposal evaluated |
| `lobe_id` | `string` | Proposing lobe ID |
| `frozen_ok` | `bool` | Gate 1: manifest SHA-256 + `sha256sum -c` |
| `passed_tests` | `bool` | Gate 2: unit/contract tests |
| `passed_guard` | `bool` | Gate 3: anti-gaming & structural guard |
| `score` | `float \| null` | Gate 4: deterministic scalar score (present iff all gates pass) |
| `delta` | `float \| null` | `score - baseline_score` (negative = improvement) |
| `wall_s` | `float` | Verification wall-clock seconds |
| `failure_trace` | `FailureTrace \| null` | `exit_code`, `failed_tests`, `stderr_tail` when any gate fails |

## 5. `DomainSpec` (`domain.json` Manifest)

Optional declarative manifest placed at the root of any target repository so `DeterministicVerifier` can verify arbitrary languages/domains without changing core runner code:

```json
{
  "name": "pricing-guard",
  "description": "Deterministic asymmetric quote calibration (Python)",
  "target_files": ["pricing.py"],
  "frozen_manifest": "FROZEN.sha256",
  "test_cmd": ["python3", "-m", "unittest", "test_pricing.py"],
  "guard_cmd": ["python3", "eval/guard.py"],
  "score_cmd": ["python3", "eval/score.py"],
  "score_regex": "^pricing_loss\\s+([0-9]+(?:\\.[0-9]+)?)$",
  "metric_name": "pricing_loss"
}
```

## 6. `PolicyPatch` (Phase 2 Meta-Lobe -> Safety Validator)

Self-rewriting harness rule proposal validated by `validate_meta_patch()` before seeded replay:
- **Allowed keys:** `routing_order` (strict permutation of active lobes), `plateau_rounds_before_escalate`, `per_lobe_timeout_s`, `temp_bands`, `eviction_window_rounds`, `repair_trigger_max_failed_tests`, `min_keep_improvement_pct`, `memory_watchdog_min_free_mb` (>= 2048).
- **Hard-rejected:** Any reference to frozen files, verifier commands, test suites, unknown top-level keys, empty updates, or safety-floor reductions.
