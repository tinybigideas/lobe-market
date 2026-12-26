"""Unit tests for the Phase 2 meta-lobe safety-bounds validator and proposal rules."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from lobe_market.backends import MockBackend
from lobe_market.market import LobeMarketRunner
from lobe_market.meta_lobe import analyze_run, propose_policy_patch, validate_meta_patch
from lobe_market.policy import Policy, PolicyValidationError

REPO_ROOT = Path(__file__).resolve().parent.parent


def _patch(updates: dict, **extra: object) -> dict:
    d = {"patch_id": "t", "proposed_by": "meta_lobe", "reason": "unit test", "updates": updates}
    d.update(extra)
    return d


class MetaValidatorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.policy = Policy.load(REPO_ROOT / "policy.json")

    def test_valid_patch_passes_and_bumps_version(self) -> None:
        _, updated = validate_meta_patch(self.policy, _patch({
            "plateau_rounds_before_escalate": 1,
            "temp_bands": {"scout": [0.85, 1.0]},
            "repair_trigger_max_failed_tests": 5,
        }))
        self.assertEqual(updated.version, self.policy.version + 1)
        self.assertEqual(updated.temp_bands["scout"], (0.85, 1.0))

    def test_valid_routing_permutation_passes(self) -> None:
        _, updated = validate_meta_patch(self.policy, _patch(
            {"routing_order": ["surgeon", "scout", "deep_thinker", "falsifier"]}))
        self.assertEqual(updated.routing_order[0], "surgeon")

    def _reject(self, data: dict) -> None:
        with self.assertRaises(PolicyValidationError):
            validate_meta_patch(self.policy, data)

    def test_rejects_frozen_tests_verifier_watchdog_keys(self) -> None:
        for key in ("frozen_files", "frozen_manifest", "FROZEN.sha256", "test_files", "verifier_commands",
                    "guard_script", "score_script", "memory_watchdog_disabled", "lobes"):
            self._reject(_patch({key: []}))

    def test_rejects_forbidden_targets_in_values(self) -> None:
        self._reject(_patch({"routing_order": ["scout", "surgeon", "deep_thinker", "test/routing.test.mjs"]}))
        self._reject(_patch({"per_lobe_timeout_s": {"scout": 300}, "routing_order": ["eval/guard.mjs"]}))

    def test_rejects_unknown_top_level_field(self) -> None:
        self._reject(_patch({"plateau_rounds_before_escalate": 1}, verifier_commands=["true"]))

    def test_rejects_lowering_watchdog_floor(self) -> None:
        self._reject(_patch({"memory_watchdog_min_free_mb": 512}))
        self._reject(_patch({"memory_watchdog_min_free_mb": 2048}))  # below incumbent 3072
        _, ok = validate_meta_patch(self.policy, _patch({"memory_watchdog_min_free_mb": 4096}))
        self.assertEqual(ok.memory_watchdog_min_free_mb, 4096)

    def test_rejects_out_of_bounds_and_wrong_types(self) -> None:
        self._reject(_patch({"temp_bands": {"scout": [0.5, 2.5]}}))
        self._reject(_patch({"temp_bands": {"scout": [1.2, 0.9]}}))
        self._reject(_patch({"temp_bands": {"unknown_role": [0.5, 0.9]}}))
        self._reject(_patch({"per_lobe_timeout_s": {"scout": 5}}))
        self._reject(_patch({"per_lobe_timeout_s": {"scout": 99999}}))
        self._reject(_patch({"per_lobe_timeout_s": {"scout": "300"}}))
        self._reject(_patch({"per_lobe_timeout_s": {"ghost": 300}}))
        self._reject(_patch({"plateau_rounds_before_escalate": 0}))
        self._reject(_patch({"plateau_rounds_before_escalate": 1.5}))
        self._reject(_patch({"plateau_rounds_before_escalate": True}))
        self._reject(_patch({"min_keep_improvement_pct": float("nan")}))

    def test_rejects_routing_that_drops_or_duplicates_lobes(self) -> None:
        self._reject(_patch({"routing_order": ["scout", "surgeon"]}))
        self._reject(_patch({"routing_order": ["scout", "scout", "surgeon", "falsifier"]}))

    def test_rejects_watchdog_disable_key_even_though_floor_key_is_allowed(self) -> None:
        self._reject(_patch({"memory_watchdog_disabled": True}))

    def test_rejects_empty_updates(self) -> None:
        self._reject(_patch({}))


class MetaProposalTests(unittest.TestCase):
    def test_proposal_from_mock_run_ledger(self) -> None:
        policy = Policy.load(REPO_ROOT / "policy.json")
        with tempfile.TemporaryDirectory(prefix="lobe-market-meta-test-") as tmp:
            run = Path(tmp) / "run"
            runner = LobeMarketRunner(
                source_repo=REPO_ROOT / "sandbox-fixture",
                policy=policy,
                backend=MockBackend(),
                run_dir=run,
            )
            runner.run(epochs=2, rounds_per_epoch=3)
            self.assertTrue((run / "ledger.jsonl").exists())
            analysis = analyze_run(run, policy)
            patch = propose_policy_patch(analysis, policy)
            _, updated = validate_meta_patch(policy, patch)
        self.assertEqual(updated.version, policy.version + 1)
        self.assertGreater(analysis.summary()["patch_calls"], 0)


if __name__ == "__main__":
    unittest.main()
