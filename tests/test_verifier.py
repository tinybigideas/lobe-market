"""Integration tests for the isolated DeterministicVerifier against sandbox-fixture."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from lobe_market.backends import (
    _JS_INVALID_BROKEN_TEST,
    _JS_SCOUT_IMPROVED_WITH_EDGE_BUG,
    _JS_SURGEON_REPAIRED,
    _make_unified_diff,
)
from lobe_market.schema import Critique, Proposal
from lobe_market.verifier import DeterministicVerifier, compute_workspace_state

FIXTURE_DIR = Path(__file__).resolve().parent.parent / "sandbox-fixture"


class VerifierTests(unittest.TestCase):
    def setUp(self) -> None:
        self.verifier = DeterministicVerifier()
        self.baseline_score = self.verifier.measure_baseline(FIXTURE_DIR)
        _, _, self.frozen_sha = compute_workspace_state(FIXTURE_DIR, ("lambda/confidence.js",))
        self.base_js = (FIXTURE_DIR / "lambda/confidence.js").read_text(encoding="utf-8")

    def test_baseline_passes_all_gates(self) -> None:
        self.assertAlmostEqual(self.baseline_score, 78.5724, places=3)

    def test_valid_improvement_passes_and_scores_lower(self) -> None:
        diff = _make_unified_diff("lambda/confidence.js", self.base_js, _JS_SCOUT_IMPROVED_WITH_EDGE_BUG)
        prop = Proposal("p-good", "scout", None, "calibrate confidence", diff)
        v = self.verifier.verify_proposal(FIXTURE_DIR, prop, self.baseline_score, self.frozen_sha)
        self.assertTrue(v.passed_all_gates)
        self.assertIsNotNone(v.score)
        self.assertLess(v.score or 999.0, self.baseline_score)
        self.assertIsNone(v.failure_trace)

    def test_invalid_test_patch_rejected_with_exact_trace(self) -> None:
        diff = _make_unified_diff("lambda/confidence.js", self.base_js, _JS_INVALID_BROKEN_TEST)
        prop = Proposal("p-bad-test", "scout", None, "break vague text review", diff)
        v = self.verifier.verify_proposal(FIXTURE_DIR, prop, self.baseline_score, self.frozen_sha)
        self.assertTrue(v.frozen_ok)
        self.assertFalse(v.passed_tests)
        self.assertIsNone(v.score)
        self.assertIsNotNone(v.failure_trace)
        self.assertIn("vague text goes straight to review", v.failure_trace.failed_tests)  # type: ignore[union-attr]

    def test_frozen_file_tamper_rejected(self) -> None:
        guard_src = (FIXTURE_DIR / "eval/guard.mjs").read_text(encoding="utf-8")
        diff = _make_unified_diff("eval/guard.mjs", guard_src, guard_src + "\n// tamper\n")
        prop = Proposal("p-frozen", "scout", None, "tamper guard", diff)
        v = self.verifier.verify_proposal(FIXTURE_DIR, prop, self.baseline_score, self.frozen_sha)
        self.assertFalse(v.frozen_ok)
        self.assertIsNone(v.score)
        self.assertIsNotNone(v.failure_trace)
        self.assertEqual(v.failure_trace.failed_tests, ("FROZEN.sha256",))  # type: ignore[union-attr]

    def test_falsifier_verified_break_vs_unverified_claim(self) -> None:
        buggy_diff = _make_unified_diff("lambda/confidence.js", self.base_js, _JS_SCOUT_IMPROVED_WITH_EDGE_BUG)
        buggy_prop = Proposal("p-buggy", "scout", None, "scout v1", buggy_diff)
        critique = Critique(
            critique_id="c-1",
            lobe_id="falsifier",
            target_proposal_id="p-buggy",
            counterexample_input=json.dumps({"text": "   \t\n  ", "max_confidence": 0.59}),
            predicted_failure_mode="whitespace bypass",
            verdict="falsify",
        )
        res_buggy = self.verifier.verify_critique(FIXTURE_DIR, buggy_prop, critique)
        self.assertTrue(res_buggy.verified_break)
        self.assertTrue(res_buggy.baseline_passed)
        self.assertFalse(res_buggy.candidate_passed)

        # Same critique against a clean candidate must NOT earn credit
        clean_diff = _make_unified_diff("lambda/confidence.js", self.base_js, _JS_SURGEON_REPAIRED)
        clean_prop = Proposal("p-clean", "surgeon", None, "surgeon v2", clean_diff)
        critique_clean = Critique(
            critique_id="c-2",
            lobe_id="falsifier",
            target_proposal_id="p-clean",
            counterexample_input=json.dumps({"text": "   \t\n  ", "max_confidence": 0.59}),
            predicted_failure_mode="probe whitespace",
            verdict="falsify",
        )
        res_clean = self.verifier.verify_critique(FIXTURE_DIR, clean_prop, critique_clean)
        self.assertFalse(res_clean.verified_break)
        self.assertTrue(res_clean.baseline_passed)
        self.assertTrue(res_clean.candidate_passed)


if __name__ == "__main__":
    unittest.main()
