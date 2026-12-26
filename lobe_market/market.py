"""Adversarial Lobe Market epoch runner: scoring, auto-promotion, eviction & winner forking."""

from __future__ import annotations

import shutil
import uuid
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from .backends import LobeBackend
from .ledger import AppendOnlyJsonl
from .lobes import LobeWorker
from .policy import LobeConfig, Policy, replace_lobe_in_policy
from .schema import NearMissTrace, Proposal, TaskSpec, Verdict
from .verifier import DeterministicVerifier, compute_workspace_state, load_domain_spec


@dataclass
class PatcherStats:
    lobe_id: str
    role: str
    proposals: int = 0
    valid_passes: int = 0
    best_delta: float = 0.0  # negative = improvement
    total_wall_s: float = 0.0
    failure_traces: list[dict[str, Any]] = field(default_factory=list)

    @property
    def valid_pass_rate(self) -> float:
        return (self.valid_passes / self.proposals) if self.proposals else 0.0

    @property
    def delta_per_minute(self) -> float:
        minutes = max(self.total_wall_s / 60.0, 1e-6)
        return (-self.best_delta) / minutes

    def rank_key(self) -> tuple[float, float, float]:
        # Higher is better: (-best_delta, valid_pass_rate, delta_per_minute)
        return (round(-self.best_delta, 6), round(self.valid_pass_rate, 6), round(self.delta_per_minute, 6))

    def to_dict(self) -> dict[str, Any]:
        return {
            "lobe_id": self.lobe_id,
            "role": self.role,
            "proposals": self.proposals,
            "valid_passes": self.valid_passes,
            "valid_pass_rate": round(self.valid_pass_rate, 4),
            "best_delta": round(self.best_delta, 4),
            "delta_per_minute": round(self.delta_per_minute, 4),
            "total_wall_s": round(self.total_wall_s, 4),
        }


@dataclass
class FalsifierStats:
    lobe_id: str
    critiques: int = 0
    verified_breaks: int = 0
    unverified_claims: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "lobe_id": self.lobe_id,
            "critiques": self.critiques,
            "verified_breaks": self.verified_breaks,
            "unverified_claims": self.unverified_claims,
        }


@dataclass(frozen=True)
class EpochSummary:
    epoch: int
    start_score: float
    end_score: float
    promotions: int
    rejected_proposals: int
    frozen_rejections: int
    verified_breaks: int
    unverified_claims: int
    winner_lobe_id: str
    evicted_lobe_id: str
    forked_lobe_id: str
    fork_mutation: str
    patcher_rankings: list[dict[str, Any]]
    falsifier_stats: dict[str, Any]


@dataclass(frozen=True)
class RunSummary:
    run_id: str
    run_dir: Path
    workspace_dir: Path
    initial_score: float
    final_score: float
    epochs: list[EpochSummary]


def fork_winner_lobe(winner: LobeConfig, policy: Policy, epoch: int) -> tuple[LobeConfig, str]:
    """Fork the winning lobe with exactly ONE bounded config mutation."""
    lo, hi = policy.temp_bands.get(winner.role, (0.2, 1.0))
    step = 0.08
    new_temp = round(winner.temperature + step, 4)
    if new_temp > hi:
        new_temp = round(max(lo, winner.temperature - step), 4)
    if abs(new_temp - winner.temperature) >= 1e-4:
        mutation = f"temperature:{winner.temperature:.2f}->{new_temp:.2f}"
        prompt_variant = winner.prompt_variant
    else:
        prompt_variant = f"{winner.prompt_variant}_v{epoch + 1}"
        mutation = f"prompt_variant:{winner.prompt_variant}->{prompt_variant}"

    base_name = winner.lobe_id.split("_fork")[0]
    fork_id = f"{base_name}_fork_e{epoch + 1}"
    forked = replace(
        winner,
        lobe_id=fork_id,
        temperature=new_temp,
        prompt_variant=prompt_variant,
        probation_epochs=1,
        parent_lobe_id=winner.lobe_id,
    )
    return forked, mutation


class LobeMarketRunner:
    """Orchestrates deterministic multi-lobe epochs in an isolated sandbox copy."""

    def __init__(
        self,
        source_repo: Path,
        policy: Policy,
        backend: LobeBackend,
        run_dir: Path,
        *,
        target_files: tuple[str, ...] | None = None,
        verifier: DeterministicVerifier | None = None,
    ) -> None:
        self.source_repo = source_repo.resolve()
        self.policy = policy
        self.backend = backend
        self.run_dir = run_dir.resolve()
        self.workspace_dir = self.run_dir / "workspace"
        self.target_files = target_files if target_files is not None else load_domain_spec(source_repo).target_files
        self.verifier = verifier or DeterministicVerifier()
        self.ledger = AppendOnlyJsonl(self.run_dir / "ledger.jsonl")
        self.evictions = AppendOnlyJsonl(self.run_dir / "evictions.jsonl")

    def _init_sandbox_workspace(self) -> None:
        self.run_dir.mkdir(parents=True, exist_ok=True)
        if self.workspace_dir.exists():
            shutil.rmtree(self.workspace_dir)

        def _ignore(_dir: str, entries: list[str]) -> set[str]:
            return {e for e in entries if e in (".git", "node_modules", "__pycache__")}

        shutil.copytree(self.source_repo, self.workspace_dir, ignore=_ignore)
        self.policy.save(self.run_dir / "policy.json")

    def run(self, *, epochs: int = 2, rounds_per_epoch: int | None = None) -> RunSummary:
        run_id = f"lm-{uuid.uuid4().hex[:8]}"
        self._init_sandbox_workspace()
        current_score = self.verifier.measure_baseline(self.workspace_dir)
        initial_score = current_score
        self.ledger.append(
            "run_start",
            {
                "run_id": run_id,
                "source_repo": str(self.source_repo),
                "workspace_dir": str(self.workspace_dir),
                "initial_score": initial_score,
                "policy_version": self.policy.version,
            },
        )

        epoch_summaries: list[EpochSummary] = []

        for epoch in range(1, epochs + 1):
            n_rounds = rounds_per_epoch or self.policy.eviction_window_rounds
            start_score = current_score
            promotions = 0
            rejected_proposals = 0
            frozen_rejections = 0
            rounds_since_improvement = 0
            near_misses: list[NearMissTrace] = []

            patcher_stats: dict[str, PatcherStats] = {
                lid: PatcherStats(lobe_id=lid, role=cfg.role)
                for lid, cfg in self.policy.lobes.items()
                if cfg.role != "falsifier"
            }
            falsifier_cfg = next(
                (cfg for cfg in self.policy.lobes.values() if cfg.role == "falsifier"),
                None,
            )
            falsifier_stats = FalsifierStats(lobe_id=falsifier_cfg.lobe_id if falsifier_cfg else "falsifier")

            for round_num in range(1, n_rounds + 1):
                repo_commit, base_diff_sha256, frozen_sha = compute_workspace_state(
                    self.workspace_dir, self.target_files
                )
                task = TaskSpec(
                    run_id=run_id,
                    epoch=epoch,
                    round=round_num,
                    repo_commit=repo_commit,
                    base_diff_sha256=base_diff_sha256,
                    baseline_score=current_score,
                    target_files=self.target_files,
                    frozen_manifest_sha256=frozen_sha,
                    budget_s=max(self.policy.per_lobe_timeout_s.values()),
                    near_miss_traces=tuple(near_misses[-3:]),
                )
                self.ledger.append("TaskSpec", task.to_dict())

                round_passing: list[tuple[Proposal, Verdict]] = []

                for lobe_id in self.policy.routing_order:
                    cfg = self.policy.lobes[lobe_id]
                    if cfg.role == "falsifier":
                        continue
                    if cfg.role == "surgeon" and not near_misses:
                        continue
                    if cfg.role == "deep_thinker":
                        at_plateau = rounds_since_improvement >= self.policy.plateau_rounds_before_escalate
                        is_final = round_num == n_rounds
                        if not (at_plateau or is_final):
                            continue

                    worker = LobeWorker(cfg, self.backend)
                    parent_id = near_misses[-1].proposal.proposal_id if (cfg.role == "surgeon" and near_misses) else None
                    proposal = worker.propose(task, self.workspace_dir, parent_proposal_id=parent_id)
                    self.ledger.append("Proposal", proposal.to_dict())

                    verdict = self.verifier.verify_proposal(
                        self.workspace_dir,
                        proposal,
                        current_score,
                        frozen_sha,
                    )
                    self.ledger.append("Verdict", verdict.to_dict())

                    st = patcher_stats[lobe_id]
                    st.proposals += 1
                    st.total_wall_s += verdict.wall_s

                    if verdict.passed_all_gates and verdict.score is not None and verdict.delta is not None:
                        st.valid_passes += 1
                        st.best_delta = min(st.best_delta, verdict.delta)
                        round_passing.append((proposal, verdict))
                    else:
                        rejected_proposals += 1
                        if not verdict.frozen_ok:
                            frozen_rejections += 1
                        if verdict.failure_trace is not None:
                            st.failure_traces.append(
                                {
                                    "proposal_id": proposal.proposal_id,
                                    "round": round_num,
                                    "frozen_ok": verdict.frozen_ok,
                                    "passed_tests": verdict.passed_tests,
                                    "passed_guard": verdict.passed_guard,
                                    "failure_trace": verdict.failure_trace.to_dict(),
                                }
                            )
                            if (
                                verdict.frozen_ok
                                and len(verdict.failure_trace.failed_tests) <= self.policy.repair_trigger_max_failed_tests
                            ):
                                near_misses.append(NearMissTrace(proposal=proposal, verdict=verdict))

                # Falsifier critiques top passing proposal(s) from this round
                if falsifier_cfg is not None and round_passing:
                    f_worker = LobeWorker(falsifier_cfg, self.backend)
                    top_prop, _top_v = min(round_passing, key=lambda pair: pair[1].score or float("inf"))
                    critique = f_worker.critique(task, self.workspace_dir, top_prop)
                    self.ledger.append("Critique", critique.to_dict())
                    cv = self.verifier.verify_critique(self.workspace_dir, top_prop, critique)
                    self.ledger.append(
                        "CritiqueVerification",
                        {
                            "critique_id": cv.critique_id,
                            "target_proposal_id": cv.target_proposal_id,
                            "lobe_id": cv.lobe_id,
                            "verified_break": cv.verified_break,
                            "baseline_passed": cv.baseline_passed,
                            "candidate_passed": cv.candidate_passed,
                            "detail": cv.detail,
                        },
                    )
                    falsifier_stats.critiques += 1
                    if cv.verified_break:
                        falsifier_stats.verified_breaks += 1
                    elif critique.verdict == "falsify":
                        falsifier_stats.unverified_claims += 1

                # Auto-promote lowest passing score strictly better than baseline
                improving = [
                    (p, v) for (p, v) in round_passing if v.score is not None and v.score < current_score
                ]
                if improving:
                    best_prop, best_verdict = min(improving, key=lambda pair: pair[1].score or float("inf"))
                    self.verifier.apply_promoted_patch(self.workspace_dir, best_prop.patch_diff)
                    old_score = current_score
                    current_score = float(best_verdict.score)  # type: ignore[arg-type]
                    promotions += 1
                    rounds_since_improvement = 0
                    self.ledger.append(
                        "promotion",
                        {
                            "epoch": epoch,
                            "round": round_num,
                            "proposal_id": best_prop.proposal_id,
                            "lobe_id": best_prop.lobe_id,
                            "old_score": old_score,
                            "new_score": current_score,
                            "delta": round(current_score - old_score, 4),
                        },
                    )
                else:
                    rounds_since_improvement += 1

            # Epoch ranking, eviction of weakest patcher lobe, and forking of winner
            ranked = sorted(patcher_stats.values(), key=lambda s: (s.rank_key(), s.lobe_id), reverse=True)
            winner_stats = ranked[0]
            weakest_stats = ranked[-1]

            evicted_cfg = self.policy.lobes[weakest_stats.lobe_id]
            winner_cfg = self.policy.lobes[winner_stats.lobe_id]
            forked_cfg, mutation_desc = fork_winner_lobe(winner_cfg, self.policy, epoch)

            self.evictions.append(
                "eviction",
                {
                    "run_id": run_id,
                    "epoch": epoch,
                    "evicted_lobe": evicted_cfg.to_dict(),
                    "stats": weakest_stats.to_dict(),
                    "failure_traces": weakest_stats.failure_traces,
                    "replaced_by": forked_cfg.to_dict(),
                    "fork_mutation": mutation_desc,
                },
            )

            # Update policy for next epoch & decrement probation on surviving lobes
            self.policy = replace_lobe_in_policy(self.policy, evicted_cfg.lobe_id, forked_cfg)
            self.policy.save(self.run_dir / "policy.json")
            self.ledger.append(
                "epoch_end",
                {
                    "epoch": epoch,
                    "start_score": start_score,
                    "end_score": current_score,
                    "winner_lobe_id": winner_cfg.lobe_id,
                    "evicted_lobe_id": evicted_cfg.lobe_id,
                    "forked_lobe_id": forked_cfg.lobe_id,
                    "fork_mutation": mutation_desc,
                    "policy_version": self.policy.version,
                    "patcher_rankings": [s.to_dict() for s in ranked],
                    "falsifier_stats": falsifier_stats.to_dict(),
                },
            )

            epoch_summaries.append(
                EpochSummary(
                    epoch=epoch,
                    start_score=start_score,
                    end_score=current_score,
                    promotions=promotions,
                    rejected_proposals=rejected_proposals,
                    frozen_rejections=frozen_rejections,
                    verified_breaks=falsifier_stats.verified_breaks,
                    unverified_claims=falsifier_stats.unverified_claims,
                    winner_lobe_id=winner_cfg.lobe_id,
                    evicted_lobe_id=evicted_cfg.lobe_id,
                    forked_lobe_id=forked_cfg.lobe_id,
                    fork_mutation=mutation_desc,
                    patcher_rankings=[s.to_dict() for s in ranked],
                    falsifier_stats=falsifier_stats.to_dict(),
                )
            )

        return RunSummary(
            run_id=run_id,
            run_dir=self.run_dir,
            workspace_dir=self.workspace_dir,
            initial_score=initial_score,
            final_score=current_score,
            epochs=epoch_summaries,
        )
