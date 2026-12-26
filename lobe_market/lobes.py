"""All 4 competing lobe roles speaking the identical typed wire contract."""

from __future__ import annotations

import uuid
from pathlib import Path

from .backends import LobeBackend
from .policy import LobeConfig
from .schema import Critique, Proposal, TaskSpec


def _build_patch_prompt(lobe: LobeConfig, task: TaskSpec, workspace_dir: Path) -> str:
    target_rel = task.target_files[0]
    current_src = (workspace_dir / target_rel).read_text(encoding="utf-8")
    sections = [
        f"Role: {lobe.role} ({lobe.lobe_id}), mode={lobe.mode}, variant={lobe.prompt_variant}",
        f"Epoch {task.epoch} Round {task.round} | Baseline confidence_cost={task.baseline_score:.4f} (lower is better)",
        f"Target file (ONLY file you may edit): {target_rel}",
        "NEVER modify FROZEN.sha256, test/*.test.mjs, or eval/*.mjs.",
        "Return a line 'Hypothesis: <one sentence>' followed by a unified diff in a ```diff block.",
        f"Current {target_rel}:\n```javascript\n{current_src}\n```",
    ]
    if lobe.role == "surgeon" and task.near_miss_traces:
        sections.append("Near-miss failure traces to repair without touching tests:")
        for nm in task.near_miss_traces[:2]:
            ft = nm.verdict.failure_trace
            sections.append(
                f"- Proposal {nm.proposal.proposal_id} ({nm.proposal.lobe_id}): "
                f"failed_tests={list(ft.failed_tests) if ft else []}, "
                f"stderr={ft.stderr_tail[:300] if ft else ''}"
            )
    return "\n\n".join(sections)


def _build_critique_prompt(
    lobe: LobeConfig,
    task: TaskSpec,
    target_proposal: Proposal,
) -> str:
    return (
        f"Role: {lobe.role} ({lobe.lobe_id}). Target proposal: {target_proposal.proposal_id}.\n"
        f"Hypothesis: {target_proposal.hypothesis}\n"
        f"Patch diff:\n{target_proposal.patch_diff}\n\n"
        "Respond with JSON: {\"verdict\": \"falsify\"|\"pass\", "
        "\"counterexample_input\": {\"text\": \"...\", \"max_confidence\": 0.59}, "
        "\"predicted_failure_mode\": \"...\"}."
    )


class LobeWorker:
    """Stateless worker wrapper around a LobeConfig + backend."""

    def __init__(self, config: LobeConfig, backend: LobeBackend) -> None:
        self.config = config
        self.backend = backend

    def propose(
        self,
        task: TaskSpec,
        workspace_dir: Path,
        *,
        parent_proposal_id: str | None = None,
    ) -> Proposal:
        prompt = _build_patch_prompt(self.config, task, workspace_dir)
        hypothesis, patch_diff = self.backend.generate_patch(self.config, task, workspace_dir, prompt)
        return Proposal(
            proposal_id=str(uuid.uuid4()),
            lobe_id=self.config.lobe_id,
            parent_proposal_id=parent_proposal_id,
            hypothesis=hypothesis,
            patch_diff=patch_diff,
        )

    def critique(
        self,
        task: TaskSpec,
        workspace_dir: Path,
        target_proposal: Proposal,
    ) -> Critique:
        prompt = _build_critique_prompt(self.config, task, target_proposal)
        verdict, counterexample_input, predicted_failure_mode = self.backend.generate_critique(
            self.config,
            task,
            workspace_dir,
            target_proposal.proposal_id,
            target_proposal.patch_diff,
            prompt,
        )
        return Critique(
            critique_id=str(uuid.uuid4()),
            lobe_id=self.config.lobe_id,
            target_proposal_id=target_proposal.proposal_id,
            counterexample_input=counterexample_input,
            predicted_failure_mode=predicted_failure_mode,
            verdict="falsify" if verdict == "falsify" else "pass",
        )
