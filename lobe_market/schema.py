"""Immutable typed wire envelopes for the Adversarial Lobe Market protocol."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from typing import Any, Literal

CritiqueVerdict = Literal["pass", "falsify"]


class SchemaValidationError(ValueError):
    """Raised when a wire envelope fails strict type or invariant validation."""


def _require_str(value: Any, field: str, *, allow_empty: bool = False) -> str:
    if not isinstance(value, str):
        raise SchemaValidationError(f"{field} must be a string, got {type(value).__name__}")
    if not allow_empty and not value.strip():
        raise SchemaValidationError(f"{field} must be a non-empty string")
    return value


def _require_int(value: Any, field: str, *, minimum: int | None = None) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise SchemaValidationError(f"{field} must be an int, got {type(value).__name__}")
    if minimum is not None and value < minimum:
        raise SchemaValidationError(f"{field} must be >= {minimum}, got {value}")
    return value


def _require_float(value: Any, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise SchemaValidationError(f"{field} must be a number, got {type(value).__name__}")
    val = float(value)
    if not math.isfinite(val):
        raise SchemaValidationError(f"{field} must be finite, got {value}")
    return val


def _require_bool(value: Any, field: str) -> bool:
    if not isinstance(value, bool):
        raise SchemaValidationError(f"{field} must be a bool, got {type(value).__name__}")
    return value


def _require_str_tuple(value: Any, field: str) -> tuple[str, ...]:
    if not isinstance(value, (list, tuple)):
        raise SchemaValidationError(f"{field} must be a list/tuple of strings")
    items: list[str] = []
    for idx, item in enumerate(value):
        items.append(_require_str(item, f"{field}[{idx}]", allow_empty=True))
    return tuple(items)


@dataclass(frozen=True)
class FailureTrace:
    """Deterministic failure diagnostics attached to any rejected Verdict."""

    exit_code: int
    failed_tests: tuple[str, ...]
    stderr_tail: str

    def __post_init__(self) -> None:
        _require_int(self.exit_code, "failure_trace.exit_code")
        if not isinstance(self.failed_tests, tuple):
            object.__setattr__(
                self, "failed_tests", _require_str_tuple(self.failed_tests, "failure_trace.failed_tests")
            )
        else:
            _require_str_tuple(self.failed_tests, "failure_trace.failed_tests")
        _require_str(self.stderr_tail, "failure_trace.stderr_tail", allow_empty=True)

    def to_dict(self) -> dict[str, Any]:
        return {
            "exit_code": self.exit_code,
            "failed_tests": list(self.failed_tests),
            "stderr_tail": self.stderr_tail,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> FailureTrace:
        if not isinstance(data, dict):
            raise SchemaValidationError("failure_trace must be an object")
        return cls(
            exit_code=_require_int(data.get("exit_code"), "failure_trace.exit_code"),
            failed_tests=_require_str_tuple(data.get("failed_tests", []), "failure_trace.failed_tests"),
            stderr_tail=_require_str(data.get("stderr_tail", ""), "failure_trace.stderr_tail", allow_empty=True),
        )


@dataclass(frozen=True)
class Proposal:
    """Lobe -> Runner: a candidate unified diff patch with hypothesis."""

    proposal_id: str
    lobe_id: str
    parent_proposal_id: str | None
    hypothesis: str
    patch_diff: str

    def __post_init__(self) -> None:
        _require_str(self.proposal_id, "proposal_id")
        _require_str(self.lobe_id, "lobe_id")
        if self.parent_proposal_id is not None:
            _require_str(self.parent_proposal_id, "parent_proposal_id")
        _require_str(self.hypothesis, "hypothesis")
        _require_str(self.patch_diff, "patch_diff", allow_empty=True)

    def to_dict(self) -> dict[str, Any]:
        return {
            "envelope": "Proposal",
            "proposal_id": self.proposal_id,
            "lobe_id": self.lobe_id,
            "parent_proposal_id": self.parent_proposal_id,
            "hypothesis": self.hypothesis,
            "patch_diff": self.patch_diff,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Proposal:
        if not isinstance(data, dict):
            raise SchemaValidationError("Proposal must be an object")
        parent = data.get("parent_proposal_id")
        return cls(
            proposal_id=_require_str(data.get("proposal_id"), "proposal_id"),
            lobe_id=_require_str(data.get("lobe_id"), "lobe_id"),
            parent_proposal_id=None if parent is None else _require_str(parent, "parent_proposal_id"),
            hypothesis=_require_str(data.get("hypothesis"), "hypothesis"),
            patch_diff=_require_str(data.get("patch_diff", ""), "patch_diff", allow_empty=True),
        )

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), sort_keys=True)

    @classmethod
    def from_json(cls, raw: str) -> Proposal:
        return cls.from_dict(json.loads(raw))


@dataclass(frozen=True)
class Critique:
    """Falsifier Lobe -> Runner: an adversarial counterexample against a Proposal."""

    critique_id: str
    lobe_id: str
    target_proposal_id: str
    counterexample_input: str
    predicted_failure_mode: str
    verdict: CritiqueVerdict

    def __post_init__(self) -> None:
        _require_str(self.critique_id, "critique_id")
        _require_str(self.lobe_id, "lobe_id")
        _require_str(self.target_proposal_id, "target_proposal_id")
        _require_str(self.counterexample_input, "counterexample_input", allow_empty=True)
        _require_str(self.predicted_failure_mode, "predicted_failure_mode")
        if self.verdict not in ("pass", "falsify"):
            raise SchemaValidationError(f"verdict must be 'pass' or 'falsify', got {self.verdict!r}")

    def to_dict(self) -> dict[str, Any]:
        return {
            "envelope": "Critique",
            "critique_id": self.critique_id,
            "lobe_id": self.lobe_id,
            "target_proposal_id": self.target_proposal_id,
            "counterexample_input": self.counterexample_input,
            "predicted_failure_mode": self.predicted_failure_mode,
            "verdict": self.verdict,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Critique:
        if not isinstance(data, dict):
            raise SchemaValidationError("Critique must be an object")
        verdict = data.get("verdict")
        if verdict not in ("pass", "falsify"):
            raise SchemaValidationError(f"verdict must be 'pass' or 'falsify', got {verdict!r}")
        return cls(
            critique_id=_require_str(data.get("critique_id"), "critique_id"),
            lobe_id=_require_str(data.get("lobe_id"), "lobe_id"),
            target_proposal_id=_require_str(data.get("target_proposal_id"), "target_proposal_id"),
            counterexample_input=_require_str(
                data.get("counterexample_input", ""), "counterexample_input", allow_empty=True
            ),
            predicted_failure_mode=_require_str(data.get("predicted_failure_mode"), "predicted_failure_mode"),
            verdict=verdict,
        )

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), sort_keys=True)

    @classmethod
    def from_json(cls, raw: str) -> Critique:
        return cls.from_dict(json.loads(raw))


@dataclass(frozen=True)
class Verdict:
    """Deterministic Verifier -> Ledger & All Lobes: hard gate results + scalar score."""

    proposal_id: str
    lobe_id: str
    frozen_ok: bool
    passed_tests: bool
    passed_guard: bool
    score: float | None
    delta: float | None
    wall_s: float
    failure_trace: FailureTrace | None

    def __post_init__(self) -> None:
        _require_str(self.proposal_id, "proposal_id")
        _require_str(self.lobe_id, "lobe_id")
        _require_bool(self.frozen_ok, "frozen_ok")
        _require_bool(self.passed_tests, "passed_tests")
        _require_bool(self.passed_guard, "passed_guard")
        wall = _require_float(self.wall_s, "wall_s")
        if wall < 0:
            raise SchemaValidationError(f"wall_s must be >= 0, got {wall}")
        all_gates_ok = self.frozen_ok and self.passed_tests and self.passed_guard
        if all_gates_ok:
            if self.score is None or self.delta is None:
                raise SchemaValidationError("Passing Verdict must include finite score and delta")
            _require_float(self.score, "score")
            _require_float(self.delta, "delta")
            if self.failure_trace is not None:
                raise SchemaValidationError("Passing Verdict must have failure_trace=None")
        else:
            if self.score is not None or self.delta is not None:
                raise SchemaValidationError("Failing Verdict must have score=None and delta=None")
            if not isinstance(self.failure_trace, FailureTrace):
                raise SchemaValidationError("Failing Verdict must include a FailureTrace")

    @property
    def passed_all_gates(self) -> bool:
        return self.frozen_ok and self.passed_tests and self.passed_guard

    def to_dict(self) -> dict[str, Any]:
        return {
            "envelope": "Verdict",
            "proposal_id": self.proposal_id,
            "lobe_id": self.lobe_id,
            "frozen_ok": self.frozen_ok,
            "passed_tests": self.passed_tests,
            "passed_guard": self.passed_guard,
            "score": self.score,
            "delta": self.delta,
            "wall_s": round(self.wall_s, 4),
            "failure_trace": None if self.failure_trace is None else self.failure_trace.to_dict(),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Verdict:
        if not isinstance(data, dict):
            raise SchemaValidationError("Verdict must be an object")
        raw_trace = data.get("failure_trace")
        trace = None if raw_trace is None else FailureTrace.from_dict(raw_trace)
        raw_score = data.get("score")
        raw_delta = data.get("delta")
        return cls(
            proposal_id=_require_str(data.get("proposal_id"), "proposal_id"),
            lobe_id=_require_str(data.get("lobe_id"), "lobe_id"),
            frozen_ok=_require_bool(data.get("frozen_ok"), "frozen_ok"),
            passed_tests=_require_bool(data.get("passed_tests"), "passed_tests"),
            passed_guard=_require_bool(data.get("passed_guard"), "passed_guard"),
            score=None if raw_score is None else _require_float(raw_score, "score"),
            delta=None if raw_delta is None else _require_float(raw_delta, "delta"),
            wall_s=_require_float(data.get("wall_s"), "wall_s"),
            failure_trace=trace,
        )

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), sort_keys=True)

    @classmethod
    def from_json(cls, raw: str) -> Verdict:
        return cls.from_dict(json.loads(raw))


@dataclass(frozen=True)
class NearMissTrace:
    """Failed Proposal + Verdict pair handed to repair lobes."""

    proposal: Proposal
    verdict: Verdict

    def to_dict(self) -> dict[str, Any]:
        return {
            "proposal": self.proposal.to_dict(),
            "verdict": self.verdict.to_dict(),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> NearMissTrace:
        if not isinstance(data, dict):
            raise SchemaValidationError("NearMissTrace must be an object")
        return cls(
            proposal=Proposal.from_dict(data.get("proposal", {})),
            verdict=Verdict.from_dict(data.get("verdict", {})),
        )


@dataclass(frozen=True)
class TaskSpec:
    """Runner -> Lobe: immutable task specification for a round."""

    run_id: str
    epoch: int
    round: int
    repo_commit: str
    base_diff_sha256: str
    baseline_score: float
    target_files: tuple[str, ...]
    frozen_manifest_sha256: str
    budget_s: int
    near_miss_traces: tuple[NearMissTrace, ...] = ()

    def __post_init__(self) -> None:
        _require_str(self.run_id, "run_id")
        _require_int(self.epoch, "epoch", minimum=1)
        _require_int(self.round, "round", minimum=1)
        _require_str(self.repo_commit, "repo_commit")
        _require_str(self.base_diff_sha256, "base_diff_sha256")
        _require_float(self.baseline_score, "baseline_score")
        if not isinstance(self.target_files, tuple):
            object.__setattr__(self, "target_files", _require_str_tuple(self.target_files, "target_files"))
        else:
            _require_str_tuple(self.target_files, "target_files")
        if not self.target_files:
            raise SchemaValidationError("target_files must not be empty")
        _require_str(self.frozen_manifest_sha256, "frozen_manifest_sha256")
        _require_int(self.budget_s, "budget_s", minimum=1)
        if not isinstance(self.near_miss_traces, tuple):
            object.__setattr__(self, "near_miss_traces", tuple(self.near_miss_traces))
        for idx, item in enumerate(self.near_miss_traces):
            if not isinstance(item, NearMissTrace):
                raise SchemaValidationError(f"near_miss_traces[{idx}] must be NearMissTrace")

    def to_dict(self) -> dict[str, Any]:
        return {
            "envelope": "TaskSpec",
            "run_id": self.run_id,
            "epoch": self.epoch,
            "round": self.round,
            "repo_commit": self.repo_commit,
            "base_diff_sha256": self.base_diff_sha256,
            "baseline_score": self.baseline_score,
            "target_files": list(self.target_files),
            "frozen_manifest_sha256": self.frozen_manifest_sha256,
            "budget_s": self.budget_s,
            "near_miss_traces": [t.to_dict() for t in self.near_miss_traces],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> TaskSpec:
        if not isinstance(data, dict):
            raise SchemaValidationError("TaskSpec must be an object")
        raw_traces = data.get("near_miss_traces", [])
        if not isinstance(raw_traces, list):
            raise SchemaValidationError("near_miss_traces must be a list")
        return cls(
            run_id=_require_str(data.get("run_id"), "run_id"),
            epoch=_require_int(data.get("epoch"), "epoch", minimum=1),
            round=_require_int(data.get("round"), "round", minimum=1),
            repo_commit=_require_str(data.get("repo_commit"), "repo_commit"),
            base_diff_sha256=_require_str(data.get("base_diff_sha256"), "base_diff_sha256"),
            baseline_score=_require_float(data.get("baseline_score"), "baseline_score"),
            target_files=_require_str_tuple(data.get("target_files"), "target_files"),
            frozen_manifest_sha256=_require_str(data.get("frozen_manifest_sha256"), "frozen_manifest_sha256"),
            budget_s=_require_int(data.get("budget_s"), "budget_s", minimum=1),
            near_miss_traces=tuple(NearMissTrace.from_dict(item) for item in raw_traces),
        )

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), sort_keys=True)

    @classmethod
    def from_json(cls, raw: str) -> TaskSpec:
        return cls.from_dict(json.loads(raw))
