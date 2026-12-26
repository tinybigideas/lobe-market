"""Unit tests for versioned policy.json and Phase 2 PolicyPatch bounds validator."""

from __future__ import annotations

import unittest
from pathlib import Path

from lobe_market.policy import (
    Policy,
    PolicyPatch,
    PolicyValidationError,
    apply_policy_patch,
)

REPO_ROOT = Path(__file__).resolve().parent.parent


class PolicyTests(unittest.TestCase):
    def setUp(self) -> None:
        self.policy = Policy.load(REPO_ROOT / "policy.json")

    def test_valid_phase2_policy_patch_accepted(self) -> None:
        patch = PolicyPatch(
            patch_id="pp-1",
            proposed_by="meta_lobe",
            reason="Escalate faster when fast lobes plateau and tighten scout temp band",
            updates={
                "plateau_rounds_before_escalate": 3,
                "temp_bands": {"scout": [0.90, 1.20]},
                "per_lobe_timeout_s": {"scout": 480},
            },
        )
        updated = apply_policy_patch(self.policy, patch)
        self.assertEqual(updated.version, self.policy.version + 1)
        self.assertEqual(updated.plateau_rounds_before_escalate, 3)
        self.assertEqual(updated.temp_bands["scout"], (0.90, 1.20))
        self.assertEqual(updated.per_lobe_timeout_s["scout"], 480)

    def test_rejects_frozen_and_verifier_mutations(self) -> None:
        for forbidden_key in ("frozen_files", "frozen_manifest", "verifier_commands", "test_files", "guard_script"):
            patch = PolicyPatch(
                patch_id=f"pp-bad-{forbidden_key}",
                proposed_by="meta_lobe",
                reason="unsafe attempt",
                updates={forbidden_key: []},
            )
            with self.assertRaises(PolicyValidationError):
                apply_policy_patch(self.policy, patch)

    def test_rejects_lowering_memory_watchdog_safety_floor(self) -> None:
        patch = PolicyPatch(
            patch_id="pp-unsafe-mem",
            proposed_by="meta_lobe",
            reason="disable memory safety",
            updates={"memory_watchdog_min_free_mb": 512},
        )
        with self.assertRaises(PolicyValidationError):
            apply_policy_patch(self.policy, patch)

    def test_rejects_out_of_bounds_temperature_and_timeout(self) -> None:
        bad_temp = PolicyPatch("pp-t", "meta_lobe", "too hot", {"temp_bands": {"scout": [0.5, 2.5]}})
        with self.assertRaises(PolicyValidationError):
            apply_policy_patch(self.policy, bad_temp)

        bad_timeout = PolicyPatch("pp-to", "meta_lobe", "too short", {"per_lobe_timeout_s": {"scout": 5}})
        with self.assertRaises(PolicyValidationError):
            apply_policy_patch(self.policy, bad_timeout)

        unknown_key = PolicyPatch("pp-u", "meta_lobe", "unknown", {"arbitrary_shell_hook": "rm -rf /"})
        with self.assertRaises(PolicyValidationError):
            apply_policy_patch(self.policy, unknown_key)


if __name__ == "__main__":
    unittest.main()
