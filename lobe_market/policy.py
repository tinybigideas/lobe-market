"""Versioned policy.json and Phase 2 PolicyPatch bounds validator (Idea 4 seam)."""

from __future__ import annotations

import json
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

VALID_ROLES = frozenset({"scout", "surgeon", "falsifier", "deep_thinker"})

# Keys that a Phase 2 meta-lobe is strictly forbidden from mutating.
FORBIDDEN_POLICY_KEYS = frozenset(
    {
        "frozen_manifest",
        "frozen_files",
        "verifier_commands",
        "test_files",
        "guard_script",
        "score_script",
        "memory_watchdog_disabled",
    }
)

# Explicit allowlist of keys mutable via PolicyPatch.
MUTABLE_POLICY_KEYS = frozenset(
    {
        "routing_order",
        "plateau_rounds_before_escalate",
        "per_lobe_timeout_s",
        "temp_bands",
        "eviction_window_rounds",
        "repair_trigger_max_failed_tests",
        "min_keep_improvement_pct",
        "memory_watchdog_min_free_mb",
    }
)

MIN_MEMORY_WATCHDOG_MB = 2048
MIN_TIMEOUT_S = 30
MAX_TIMEOUT_S = 3600
MIN_TEMP = 0.0
MAX_TEMP = 1.5


class PolicyValidationError(ValueError):
    """Raised when a Policy or PolicyPatch violates schema or safety bounds."""


@dataclass(frozen=True)
class LobeConfig:
    """Configuration for a single active lobe slot."""

    lobe_id: str
    role: str
    model: str
    temperature: float
    timeout_s: int
    prompt_variant: str
    mode: str
    probation_epochs: int = 0
    parent_lobe_id: str | None = None

    def __post_init__(self) -> None:
        if not self.lobe_id or not isinstance(self.lobe_id, str):
            raise PolicyValidationError("lobe_id must be a non-empty string")
        if self.role not in VALID_ROLES:
            raise PolicyValidationError(f"role must be one of {sorted(VALID_ROLES)}, got {self.role!r}")
        if not self.model or not isinstance(self.model, str):
            raise PolicyValidationError("model must be a non-empty string")
        if not (MIN_TEMP <= self.temperature <= MAX_TEMP):
            raise PolicyValidationError(
                f"temperature for {self.lobe_id} must be in [{MIN_TEMP}, {MAX_TEMP}], got {self.temperature}"
            )
        if not (MIN_TIMEOUT_S <= self.timeout_s <= MAX_TIMEOUT_S):
            raise PolicyValidationError(
                f"timeout_s for {self.lobe_id} must be in [{MIN_TIMEOUT_S}, {MAX_TIMEOUT_S}], got {self.timeout_s}"
            )
        if self.probation_epochs < 0:
            raise PolicyValidationError("probation_epochs must be >= 0")

    def to_dict(self) -> dict[str, Any]:
        return {
            "lobe_id": self.lobe_id,
            "role": self.role,
            "model": self.model,
            "temperature": round(self.temperature, 4),
            "timeout_s": self.timeout_s,
            "prompt_variant": self.prompt_variant,
            "mode": self.mode,
            "probation_epochs": self.probation_epochs,
            "parent_lobe_id": self.parent_lobe_id,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> LobeConfig:
        if not isinstance(data, dict):
            raise PolicyValidationError("LobeConfig must be an object")
        return cls(
            lobe_id=str(data["lobe_id"]),
            role=str(data["role"]),
            model=str(data["model"]),
            temperature=float(data["temperature"]),
            timeout_s=int(data["timeout_s"]),
            prompt_variant=str(data["prompt_variant"]),
            mode=str(data["mode"]),
            probation_epochs=int(data.get("probation_epochs", 0)),
            parent_lobe_id=data.get("parent_lobe_id"),
        )


@dataclass(frozen=True)
class Policy:
    """Versioned orchestration policy loaded at every epoch boundary."""

    version: int
    routing_order: tuple[str, ...]
    plateau_rounds_before_escalate: int
    per_lobe_timeout_s: dict[str, int]
    temp_bands: dict[str, tuple[float, float]]
    eviction_window_rounds: int
    repair_trigger_max_failed_tests: int
    min_keep_improvement_pct: float
    memory_watchdog_min_free_mb: int
    lobes: dict[str, LobeConfig]

    def __post_init__(self) -> None:
        if self.version < 1:
            raise PolicyValidationError("version must be >= 1")
        if not self.routing_order:
            raise PolicyValidationError("routing_order must not be empty")
        if not (1 <= self.plateau_rounds_before_escalate <= 10):
            raise PolicyValidationError("plateau_rounds_before_escalate must be in [1, 10]")
        if not (2 <= self.eviction_window_rounds <= 20):
            raise PolicyValidationError("eviction_window_rounds must be in [2, 20]")
        if not (1 <= self.repair_trigger_max_failed_tests <= 10):
            raise PolicyValidationError("repair_trigger_max_failed_tests must be in [1, 10]")
        if not (0.0 <= self.min_keep_improvement_pct <= 50.0):
            raise PolicyValidationError("min_keep_improvement_pct must be in [0.0, 50.0]")
        if self.memory_watchdog_min_free_mb < MIN_MEMORY_WATCHDOG_MB:
            raise PolicyValidationError(
                f"memory_watchdog_min_free_mb cannot be below safety floor {MIN_MEMORY_WATCHDOG_MB} MB"
            )
        for lobe_id, timeout in self.per_lobe_timeout_s.items():
            if not (MIN_TIMEOUT_S <= timeout <= MAX_TIMEOUT_S):
                raise PolicyValidationError(
                    f"per_lobe_timeout_s[{lobe_id!r}] must be in [{MIN_TIMEOUT_S}, {MAX_TIMEOUT_S}]"
                )
        for role_or_id, band in self.temp_bands.items():
            if len(band) != 2:
                raise PolicyValidationError(f"temp_bands[{role_or_id!r}] must be a [min, max] pair")
            lo, hi = band
            if not (MIN_TEMP <= lo <= hi <= MAX_TEMP):
                raise PolicyValidationError(
                    f"temp_bands[{role_or_id!r}] must satisfy {MIN_TEMP} <= lo <= hi <= {MAX_TEMP}, got {band}"
                )
        for lobe_id in self.routing_order:
            if lobe_id not in self.lobes:
                raise PolicyValidationError(f"routing_order references unknown lobe {lobe_id!r}")

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "routing_order": list(self.routing_order),
            "plateau_rounds_before_escalate": self.plateau_rounds_before_escalate,
            "per_lobe_timeout_s": dict(self.per_lobe_timeout_s),
            "temp_bands": {k: [round(v[0], 4), round(v[1], 4)] for k, v in self.temp_bands.items()},
            "eviction_window_rounds": self.eviction_window_rounds,
            "repair_trigger_max_failed_tests": self.repair_trigger_max_failed_tests,
            "min_keep_improvement_pct": self.min_keep_improvement_pct,
            "memory_watchdog_min_free_mb": self.memory_watchdog_min_free_mb,
            "lobes": {k: v.to_dict() for k, v in self.lobes.items()},
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Policy:
        if not isinstance(data, dict):
            raise PolicyValidationError("Policy JSON must be an object")
        for forbidden in FORBIDDEN_POLICY_KEYS:
            if forbidden in data:
                raise PolicyValidationError(f"Forbidden immutable key in policy: {forbidden!r}")
        raw_bands = data.get("temp_bands", {})
        bands = {str(k): (float(v[0]), float(v[1])) for k, v in raw_bands.items()}
        raw_lobes = data.get("lobes", {})
        lobes = {str(k): LobeConfig.from_dict(v) for k, v in raw_lobes.items()}
        return cls(
            version=int(data["version"]),
            routing_order=tuple(str(x) for x in data["routing_order"]),
            plateau_rounds_before_escalate=int(data["plateau_rounds_before_escalate"]),
            per_lobe_timeout_s={str(k): int(v) for k, v in data["per_lobe_timeout_s"].items()},
            temp_bands=bands,
            eviction_window_rounds=int(data["eviction_window_rounds"]),
            repair_trigger_max_failed_tests=int(data["repair_trigger_max_failed_tests"]),
            min_keep_improvement_pct=float(data["min_keep_improvement_pct"]),
            memory_watchdog_min_free_mb=int(data["memory_watchdog_min_free_mb"]),
            lobes=lobes,
        )

    @classmethod
    def load(cls, path: Path) -> Policy:
        return cls.from_dict(json.loads(path.read_text(encoding="utf-8")))

    def save(self, path: Path) -> None:
        path.write_text(json.dumps(self.to_dict(), indent=2) + "\n", encoding="utf-8")


@dataclass(frozen=True)
class PolicyPatch:
    """Phase 2 seam: typed rule mutation proposed by a Living-System Meta-Lobe."""

    patch_id: str
    proposed_by: str
    reason: str
    updates: dict[str, Any]

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> PolicyPatch:
        if not isinstance(data, dict):
            raise PolicyValidationError("PolicyPatch must be an object")
        updates = data.get("updates")
        if not isinstance(updates, dict) or not updates:
            raise PolicyValidationError("PolicyPatch.updates must be a non-empty object")
        return cls(
            patch_id=str(data["patch_id"]),
            proposed_by=str(data["proposed_by"]),
            reason=str(data["reason"]),
            updates=updates,
        )


def apply_policy_patch(policy: Policy, patch: PolicyPatch) -> Policy:
    """Validate and apply a PolicyPatch, rejecting any unsafe or out-of-bounds mutation."""
    for key in patch.updates:
        if key in FORBIDDEN_POLICY_KEYS:
            raise PolicyValidationError(f"PolicyPatch may not touch immutable safety key: {key!r}")
        if key not in MUTABLE_POLICY_KEYS:
            raise PolicyValidationError(f"PolicyPatch key {key!r} is not in mutable allowlist")

    merged = policy.to_dict()
    for key, val in patch.updates.items():
        if key in ("per_lobe_timeout_s", "temp_bands") and isinstance(val, dict):
            existing = dict(merged[key])
            existing.update(val)
            merged[key] = existing
        else:
            merged[key] = val
    merged["version"] = policy.version + 1
    return Policy.from_dict(merged)


def replace_lobe_in_policy(policy: Policy, evicted_id: str, forked_lobe: LobeConfig) -> Policy:
    """Replace an evicted lobe slot with a forked winner lobe and bump policy version."""
    new_lobes = {k: v for k, v in policy.lobes.items() if k != evicted_id}
    new_lobes[forked_lobe.lobe_id] = forked_lobe
    new_order = tuple(forked_lobe.lobe_id if x == evicted_id else x for x in policy.routing_order)
    new_timeouts = {k: v for k, v in policy.per_lobe_timeout_s.items() if k != evicted_id}
    new_timeouts[forked_lobe.lobe_id] = forked_lobe.timeout_s
    return replace(
        policy,
        version=policy.version + 1,
        routing_order=new_order,
        per_lobe_timeout_s=new_timeouts,
        lobes=new_lobes,
    )
