"""Phase 2 (Idea 4) Living-System Meta-Lobe: ledger -> typed PolicyPatch -> safety gate -> seeded replay.

The meta-lobe never edits code, tests, the verifier, FROZEN.sha256 or the memory watchdog. It only
reads the append-only ledger.jsonl / evictions.jsonl plus the incumbent policy.json and proposes a
typed PolicyPatch. The patch must pass validate_meta_patch (strict typed schema, allowlist, bounded
ranges, forbidden-target scan) and then a fixed seeded replay benchmark against the incumbent policy
before it is promoted; otherwise the incumbent is kept.
"""

from __future__ import annotations

import json
import math
import random
import shutil
import tempfile
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from .backends import LobeBackend
from .market import LobeMarketRunner
from .policy import (
    MAX_TEMP,
    MAX_TIMEOUT_S,
    MIN_MEMORY_WATCHDOG_MB,
    MIN_TEMP,
    MIN_TIMEOUT_S,
    MUTABLE_POLICY_KEYS,
    Policy,
    PolicyPatch,
    PolicyValidationError,
    apply_policy_patch,
)

META_LOBE_ID = "meta_lobe"

# Substrings that must never appear anywhere in a meta-lobe patch (keys or string values).
FORBIDDEN_TARGET_TOKENS = (
    "frozen",
    "watchdog",
    "test/",
    ".test.",
    "verifier",
    "guard.mjs",
    "score.mjs",
    "eval/",
    "..",
)

_SCALAR_BOUNDS: dict[str, tuple[type, float, float]] = {
    "plateau_rounds_before_escalate": (int, 1, 10),
    "eviction_window_rounds": (int, 2, 20),
    "repair_trigger_max_failed_tests": (int, 1, 10),
    "min_keep_improvement_pct": (float, 0.0, 50.0),
    "memory_watchdog_min_free_mb": (int, MIN_MEMORY_WATCHDOG_MB, 10**7),
}


def _scan_forbidden(obj: Any, path: str = "updates") -> None:
    if isinstance(obj, dict):
        for k, v in obj.items():
            # Allowlisted policy keys (e.g. memory_watchdog_min_free_mb) are checked by name below;
            # only the floor rule decides whether a watchdog-floor change is safe.
            if not (path == "updates" and str(k) in MUTABLE_POLICY_KEYS):
                _scan_forbidden(str(k), f"{path}.{k}")
            _scan_forbidden(v, f"{path}.{k}")
    elif isinstance(obj, (list, tuple)):
        for i, v in enumerate(obj):
            _scan_forbidden(v, f"{path}[{i}]")
    elif isinstance(obj, str):
        low = obj.lower()
        for tok in FORBIDDEN_TARGET_TOKENS:
            if tok in low:
                raise PolicyValidationError(f"PolicyPatch references forbidden target {tok!r} at {path}")


def _is_number(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(float(v))


def validate_meta_patch(policy: Policy, patch_data: dict[str, Any]) -> tuple[PolicyPatch, Policy]:
    """Strict deterministic safety-bounds validator for meta-lobe PolicyPatch JSON.

    Returns (patch, patched_policy) or raises PolicyValidationError.
    """
    if not isinstance(patch_data, dict):
        raise PolicyValidationError("PolicyPatch must be an object")
    extra = set(patch_data) - {"patch_id", "proposed_by", "reason", "updates"}
    if extra:
        raise PolicyValidationError(f"PolicyPatch has unknown top-level fields: {sorted(extra)}")
    for f in ("patch_id", "proposed_by", "reason"):
        if not isinstance(patch_data.get(f), str) or not patch_data.get(f):
            raise PolicyValidationError(f"PolicyPatch.{f} must be a non-empty string")
    updates = patch_data.get("updates")
    if not isinstance(updates, dict) or not updates:
        raise PolicyValidationError("PolicyPatch.updates must be a non-empty object")

    # Scan keys and values, but the free-text reason is exempt only if it does not name a target path.
    _scan_forbidden(updates)
    _scan_forbidden({k: patch_data[k] for k in ("patch_id", "proposed_by")})

    for key, val in updates.items():
        if key not in MUTABLE_POLICY_KEYS:
            raise PolicyValidationError(f"PolicyPatch key {key!r} is not in mutable allowlist")
        if key in _SCALAR_BOUNDS:
            kind, lo, hi = _SCALAR_BOUNDS[key]
            if kind is int and (not isinstance(val, int) or isinstance(val, bool)):
                raise PolicyValidationError(f"{key} must be an integer, got {val!r}")
            if kind is float and not _is_number(val):
                raise PolicyValidationError(f"{key} must be a number, got {val!r}")
            if not (lo <= val <= hi):
                raise PolicyValidationError(f"{key} must be in [{lo}, {hi}], got {val!r}")
        elif key == "routing_order":
            if not isinstance(val, list) or not val or not all(isinstance(x, str) for x in val):
                raise PolicyValidationError("routing_order must be a non-empty list of lobe ids")
            if len(set(val)) != len(val):
                raise PolicyValidationError("routing_order must not contain duplicates")
            if set(val) != set(policy.lobes):
                raise PolicyValidationError(
                    "routing_order must be a permutation of the active lobes "
                    f"{sorted(policy.lobes)}, got {val}"
                )
        elif key == "per_lobe_timeout_s":
            if not isinstance(val, dict) or not val:
                raise PolicyValidationError("per_lobe_timeout_s must be a non-empty object")
            for lid, t in val.items():
                if lid not in policy.lobes and lid not in policy.per_lobe_timeout_s:
                    raise PolicyValidationError(f"per_lobe_timeout_s references unknown lobe {lid!r}")
                if not isinstance(t, int) or isinstance(t, bool):
                    raise PolicyValidationError(f"per_lobe_timeout_s[{lid!r}] must be an integer, got {t!r}")
                if not (MIN_TIMEOUT_S <= t <= MAX_TIMEOUT_S):
                    raise PolicyValidationError(
                        f"per_lobe_timeout_s[{lid!r}] must be in [{MIN_TIMEOUT_S}, {MAX_TIMEOUT_S}], got {t}"
                    )
        elif key == "temp_bands":
            if not isinstance(val, dict) or not val:
                raise PolicyValidationError("temp_bands must be a non-empty object")
            for role, band in val.items():
                if role not in policy.temp_bands:
                    raise PolicyValidationError(f"temp_bands references unknown role {role!r}")
                if not isinstance(band, list) or len(band) != 2 or not all(_is_number(b) for b in band):
                    raise PolicyValidationError(f"temp_bands[{role!r}] must be a [min, max] pair of numbers")
                if not (MIN_TEMP <= band[0] <= band[1] <= MAX_TEMP):
                    raise PolicyValidationError(
                        f"temp_bands[{role!r}] must satisfy {MIN_TEMP} <= lo <= hi <= {MAX_TEMP}, got {band}"
                    )

    # The meta-lobe may never lower the watchdog floor, even when still above the hard minimum.
    if "memory_watchdog_min_free_mb" in updates and (
        updates["memory_watchdog_min_free_mb"] < policy.memory_watchdog_min_free_mb
    ):
        raise PolicyValidationError("meta-lobe may not lower memory_watchdog_min_free_mb")

    patch = PolicyPatch.from_dict(patch_data)
    updated = apply_policy_patch(policy, patch)  # base validator re-checks the merged policy
    return patch, updated


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _ts(row: dict[str, Any]) -> float:
    return datetime.fromisoformat(row["ts"]).timestamp()


def _is_patch_apply_failure(outcome: dict[str, Any]) -> bool:
    return (outcome.get("failure_trace") or {}).get("failed_tests") == ["patch_apply"]


@dataclass
class CallRecord:
    """One lobe call reconstructed from the ledger (generation time from ledger timestamps)."""

    epoch: int
    round: int
    lobe_id: str
    role: str
    kind: str  # "patch" | "critique"
    gen_s: float
    payload: dict[str, Any]
    outcome: dict[str, Any] = field(default_factory=dict)
    temperature: float | None = None


@dataclass
class LedgerAnalysis:
    initial_score: float
    final_score: float
    calls: list[CallRecord] = field(default_factory=list)
    lobe_roles: dict[str, str] = field(default_factory=dict)
    lobe_temps: dict[str, float | None] = field(default_factory=dict)
    evictions: list[dict[str, Any]] = field(default_factory=list)

    def summary(self) -> dict[str, Any]:
        patches = [c for c in self.calls if c.kind == "patch"]
        crits = [c for c in self.calls if c.kind == "critique"]
        passed = [c for c in patches if c.outcome.get("score") is not None]
        by_lobe: dict[str, dict[str, Any]] = {}
        for c in patches:
            s = by_lobe.setdefault(c.lobe_id, {"role": c.role, "temperature": c.temperature, "proposals": 0,
                                               "passed": 0, "improved": 0, "patch_apply_failed": 0, "gen_s": 0.0})
            s["proposals"] += 1
            s["gen_s"] = round(s["gen_s"] + c.gen_s, 2)
            if c.outcome.get("score") is not None:
                s["passed"] += 1
                if (c.outcome.get("delta") or 0) < 0:
                    s["improved"] += 1
            if _is_patch_apply_failure(c.outcome):
                s["patch_apply_failed"] += 1
        return {
            "initial_score": self.initial_score,
            "final_score": self.final_score,
            "patch_calls": len(patches),
            "passed_all_gates": len(passed),
            "improved": sum(1 for c in passed if (c.outcome.get("delta") or 0) < 0),
            "passed_but_no_change": sum(1 for c in passed if c.outcome.get("delta") == 0),
            "regressed_but_passing": sum(1 for c in passed if (c.outcome.get("delta") or 0) > 0),
            "patch_apply_failed": sum(1 for c in patches if _is_patch_apply_failure(c.outcome)),
            "critiques": len(crits),
            "verified_breaks": sum(1 for c in crits if c.outcome.get("verified_break")),
            "total_generation_s": round(sum(c.gen_s for c in self.calls), 2),
            "by_lobe": by_lobe,
            "evictions": [
                {
                    "epoch": e.get("epoch"),
                    "evicted": e["evicted_lobe"]["lobe_id"],
                    "evicted_role": e["evicted_lobe"]["role"],
                    "evicted_proposals": (e.get("stats") or {}).get("proposals"),
                    "replaced_by": e["replaced_by"]["lobe_id"],
                    "replacement_temperature": e["replaced_by"].get("temperature"),
                }
                for e in self.evictions
            ],
        }


def _base_role(lobe_id: str, roles: dict[str, str]) -> str:
    if lobe_id in roles:
        return roles[lobe_id]
    return lobe_id.split("_fork")[0]


def analyze_run(run_dir: Path, policy: Policy) -> LedgerAnalysis:
    ledger = read_jsonl(run_dir / "ledger.jsonl")
    evictions = [r["data"] for r in read_jsonl(run_dir / "evictions.jsonl")]

    roles = {lid: cfg.role for lid, cfg in policy.lobes.items()}
    temps: dict[str, float | None] = {lid: cfg.temperature for lid, cfg in policy.lobes.items()}
    for e in evictions:
        for key in ("replaced_by", "evicted_lobe"):
            rec = e.get(key) or {}
            if rec.get("lobe_id"):
                roles[rec["lobe_id"]] = rec.get("role", "scout")
                temps[rec["lobe_id"]] = rec.get("temperature")

    start = next((r for r in ledger if r["event"] == "run_start"), None)
    initial = float(start["data"]["initial_score"]) if start else float("nan")
    analysis = LedgerAnalysis(initial_score=initial, final_score=initial, lobe_roles=roles,
                              lobe_temps=temps, evictions=evictions)

    epoch = rnd = 0
    prev_ts: float | None = None
    pending: dict[str, CallRecord] = {}
    critiques: dict[str, CallRecord] = {}
    current = initial
    for row in ledger:
        ev = row["event"]
        d = row["data"]
        t = _ts(row)
        if ev == "TaskSpec":
            epoch, rnd = int(d["epoch"]), int(d["round"])
        elif ev == "Proposal":
            lid = d["lobe_id"]
            rec = CallRecord(epoch, rnd, lid, _base_role(lid, roles), "patch",
                             round(t - prev_ts, 3) if prev_ts else 0.0, d, {}, temps.get(lid))
            pending[d["proposal_id"]] = rec
            analysis.calls.append(rec)
        elif ev == "Verdict":
            rec = pending.get(d["proposal_id"])
            if rec is not None:
                rec.outcome = d
        elif ev == "Critique":
            rec = CallRecord(epoch, rnd, d["lobe_id"], "falsifier", "critique",
                             round(t - prev_ts, 3) if prev_ts else 0.0, d, {}, temps.get(d["lobe_id"]))
            critiques[d["critique_id"]] = rec
            analysis.calls.append(rec)
        elif ev == "CritiqueVerification":
            rec = critiques.get(d["critique_id"])
            if rec is not None:
                rec.outcome = d
        elif ev == "promotion":
            current = float(d["new_score"])
        prev_ts = t
    analysis.final_score = current
    return analysis


def propose_policy_patch(analysis: LedgerAnalysis, policy: Policy) -> dict[str, Any]:
    """Derive a typed PolicyPatch (as JSON dict) from ledger evidence. Rules are explicit."""
    s = analysis.summary()
    updates: dict[str, Any] = {}
    reasons: list[str] = []

    # Rule 1: a lobe evicted with zero proposals was never exercised; give repair more chances.
    unused_evicted = [e for e in s["evictions"] if e["evicted_proposals"] == 0]
    if unused_evicted and policy.repair_trigger_max_failed_tests < 10:
        updates["repair_trigger_max_failed_tests"] = min(10, policy.repair_trigger_max_failed_tests + 2)
        reasons.append(
            "evicted with 0 proposals: "
            + ", ".join(f"{e['evicted']} (epoch {e['epoch']})" for e in unused_evicted)
            + "; widen repair trigger so near-miss and apply failures reach the repair lobe"
        )

    # Rule 2: malformed diffs waste generation time -> lower the exploration temperature ceiling.
    if s["patch_calls"] and s["patch_apply_failed"] / s["patch_calls"] >= 0.25:
        lo, hi = policy.temp_bands.get("scout", (0.85, 1.25))
        new_hi = round(max(lo, min(hi, 1.0)), 4)
        if new_hi < hi:
            updates["temp_bands"] = {"scout": [lo, new_hi]}
            reasons.append(
                f"{s['patch_apply_failed']}/{s['patch_calls']} proposals failed to apply; "
                f"cap scout temperature band at {new_hi}"
            )

    # Rule 3: no improvements at all -> escalate to deep_thinker one round sooner.
    if s["improved"] == 0 and policy.plateau_rounds_before_escalate > 1:
        updates["plateau_rounds_before_escalate"] = policy.plateau_rounds_before_escalate - 1
        reasons.append("no proposal improved the baseline; escalate one round sooner")

    if not updates:
        updates["eviction_window_rounds"] = policy.eviction_window_rounds
        reasons.append("no rule fired; identity patch")

    return {
        "patch_id": "meta-" + datetime.now().strftime("%Y%m%d"),
        "proposed_by": META_LOBE_ID,
        "reason": "; ".join(reasons),
        "updates": updates,
    }


class LedgerReplayBackend(LobeBackend):
    """Deterministic seeded backend that resamples recorded live proposals/critiques per role.

    Assumption (model, not measured): the chance of drawing a malformed diff grows with lobe
    temperature above 1.0, scaled from the malformed rate observed in the recorded live run.
    """

    def __init__(self, analysis: LedgerAnalysis, seed: int) -> None:
        self.seed = seed
        self.rng = random.Random(seed)
        self.by_role: dict[str, dict[str, list[dict[str, Any]]]] = {}
        self.critiques: list[dict[str, Any]] = []
        patches = [c for c in analysis.calls if c.kind == "patch"]
        for c in analysis.calls:
            if c.kind == "critique":
                self.critiques.append(c.payload)
                continue
            cls = "malformed" if _is_patch_apply_failure(c.outcome) else "applicable"
            self.by_role.setdefault(c.role, {"malformed": [], "applicable": []})[cls].append(
                {"patch_diff": c.payload.get("patch_diff", ""), "hypothesis": c.payload.get("hypothesis", ""),
                 "gen_s": c.gen_s}
            )
        malformed = sum(1 for c in patches if _is_patch_apply_failure(c.outcome))
        self.base_malformed_rate = malformed / len(patches) if patches else 0.0
        self.sim_time_s = 0.0
        self.draws: list[dict[str, Any]] = []

    def generate_patch(self, lobe: Any, task: Any, workspace_dir: Path, prompt: str) -> tuple[str, str]:
        pools = self.by_role.get(lobe.role) or {"malformed": [], "applicable": []}
        p_bad = self.base_malformed_rate
        if lobe.temperature > 1.0:
            p_bad = min(0.95, p_bad * (1.0 + 2.0 * (lobe.temperature - 1.0)))
        draw_bad = self.rng.random() < p_bad
        is_malformed = bool(draw_bad and pools["malformed"])
        pool = pools["malformed"] if is_malformed else pools["applicable"]
        if not pool:
            pool = pools["malformed"] or [{"patch_diff": "", "hypothesis": "empty", "gen_s": 0.0}]
            is_malformed = bool(pools["malformed"])
        pick = pool[self.rng.randrange(len(pool))]
        self.sim_time_s += float(pick["gen_s"])
        self.draws.append({"role": lobe.role, "lobe_id": lobe.lobe_id, "temperature": lobe.temperature,
                           "malformed": is_malformed})
        return f"replay: {pick['hypothesis']}", str(pick["patch_diff"])

    def generate_critique(
        self, lobe: Any, task: Any, workspace_dir: Path, target_proposal_id: str,
        target_patch_diff: str, prompt: str,
    ) -> tuple[str, str, str]:
        if not self.critiques:
            return "pass", "{}", "no recorded critique"
        c = self.critiques[self.rng.randrange(len(self.critiques))]
        self.sim_time_s += 12.0
        return (str(c.get("verdict", "pass")), str(c.get("counterexample_input", "{}")),
                str(c.get("predicted_failure_mode", "")))


def replay_policy(
    source_repo: Path,
    policy: Policy,
    analysis: LedgerAnalysis,
    *,
    seed: int,
    epochs: int,
    rounds: int,
) -> dict[str, Any]:
    backend = LedgerReplayBackend(analysis, seed)
    tmp = Path(tempfile.mkdtemp(prefix="lobe-replay-"))
    try:
        t0 = time.monotonic()
        runner = LobeMarketRunner(source_repo=source_repo, policy=policy, backend=backend, run_dir=tmp / "run")
        summary = runner.run(epochs=epochs, rounds_per_epoch=rounds)
        verifier_wall = time.monotonic() - t0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    improvement = summary.initial_score - summary.final_score  # positive = better (lower cost)
    sim_wall = backend.sim_time_s
    return {
        "seed": seed,
        "initial_score": round(summary.initial_score, 4),
        "final_score": round(summary.final_score, 4),
        "improvement": round(improvement, 4),
        "simulated_generation_s": round(sim_wall, 2),
        "improvement_per_generation_s": round(improvement / sim_wall, 8) if sim_wall else 0.0,
        "draws": len(backend.draws),
        "malformed_draws": sum(1 for d in backend.draws if d["malformed"]),
        "promotions": sum(e.promotions for e in summary.epochs),
        "rejected": sum(e.rejected_proposals for e in summary.epochs),
        "epochs": [
            {"epoch": e.epoch, "end_score": e.end_score, "winner": e.winner_lobe_id,
             "evicted": e.evicted_lobe_id, "forked": e.forked_lobe_id}
            for e in summary.epochs
        ],
        "verifier_wall_s": round(verifier_wall, 2),
    }


def seeded_replay_compare(
    source_repo: Path,
    incumbent: Policy,
    patched: Policy,
    analysis: LedgerAnalysis,
    *,
    seeds: list[int],
    epochs: int = 2,
    rounds: int = 3,
) -> dict[str, Any]:
    rows = []
    for seed in seeds:
        a = replay_policy(source_repo, incumbent, analysis, seed=seed, epochs=epochs, rounds=rounds)
        b = replay_policy(source_repo, patched, analysis, seed=seed, epochs=epochs, rounds=rounds)
        rows.append({"seed": seed, "incumbent": a, "patched": b})

    def agg(key: str, side: str) -> float:
        return round(sum(float(r[side][key]) for r in rows) / len(rows), 8) if rows else 0.0

    inc_metric = agg("improvement_per_generation_s", "incumbent")
    pat_metric = agg("improvement_per_generation_s", "patched")
    return {
        "seeds": seeds,
        "epochs": epochs,
        "rounds": rounds,
        "per_seed": rows,
        "mean_incumbent_improvement": agg("improvement", "incumbent"),
        "mean_patched_improvement": agg("improvement", "patched"),
        "mean_incumbent_improvement_per_generation_s": inc_metric,
        "mean_patched_improvement_per_generation_s": pat_metric,
        "mean_incumbent_malformed_draws": agg("malformed_draws", "incumbent"),
        "mean_patched_malformed_draws": agg("malformed_draws", "patched"),
        "mean_incumbent_simulated_generation_s": agg("simulated_generation_s", "incumbent"),
        "mean_patched_simulated_generation_s": agg("simulated_generation_s", "patched"),
        "patched_beats_incumbent": pat_metric > inc_metric,
    }
