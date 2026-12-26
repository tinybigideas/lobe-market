"""Unit tests for the 4 immutable typed wire envelopes."""

from __future__ import annotations

import unittest

from lobe_market.schema import (
    Critique,
    FailureTrace,
    NearMissTrace,
    Proposal,
    SchemaValidationError,
    TaskSpec,
    Verdict,
)


class SchemaTests(unittest.TestCase):
    def test_proposal_roundtrip(self) -> None:
        p = Proposal(
            proposal_id="p-1",
            lobe_id="scout",
            parent_proposal_id=None,
            hypothesis="Calibrate confidence ratio",
            patch_diff="--- a/lambda/confidence.js\n+++ b/lambda/confidence.js\n",
        )
        decoded = Proposal.from_json(p.to_json())
        self.assertEqual(decoded, p)

    def test_critique_validation(self) -> None:
        c = Critique(
            critique_id="c-1",
            lobe_id="falsifier",
            target_proposal_id="p-1",
            counterexample_input='{"text": "   ", "max_confidence": 0.59}',
            predicted_failure_mode="whitespace bypass",
            verdict="falsify",
        )
        self.assertEqual(Critique.from_json(c.to_json()), c)
        with self.assertRaises(SchemaValidationError):
            Critique(
                critique_id="c-2",
                lobe_id="falsifier",
                target_proposal_id="p-1",
                counterexample_input="{}",
                predicted_failure_mode="bad",
                verdict="maybe",  # type: ignore[arg-type]
            )

    def test_verdict_invariants(self) -> None:
        passing = Verdict(
            proposal_id="p-1",
            lobe_id="scout",
            frozen_ok=True,
            passed_tests=True,
            passed_guard=True,
            score=66.7908,
            delta=-11.7816,
            wall_s=0.12,
            failure_trace=None,
        )
        self.assertTrue(passing.passed_all_gates)
        self.assertEqual(Verdict.from_json(passing.to_json()), passing)

        # Passing verdict cannot omit score
        with self.assertRaises(SchemaValidationError):
            Verdict(
                proposal_id="p-1",
                lobe_id="scout",
                frozen_ok=True,
                passed_tests=True,
                passed_guard=True,
                score=None,
                delta=None,
                wall_s=0.1,
                failure_trace=None,
            )

        # Failing verdict must have score=None and non-null failure_trace
        with self.assertRaises(SchemaValidationError):
            Verdict(
                proposal_id="p-2",
                lobe_id="scout",
                frozen_ok=False,
                passed_tests=False,
                passed_guard=False,
                score=50.0,
                delta=-1.0,
                wall_s=0.1,
                failure_trace=FailureTrace(exit_code=1, failed_tests=("FROZEN.sha256",), stderr_tail="mismatch"),
            )

        with self.assertRaises(SchemaValidationError):
            Verdict(
                proposal_id="p-2",
                lobe_id="scout",
                frozen_ok=True,
                passed_tests=False,
                passed_guard=False,
                score=None,
                delta=None,
                wall_s=0.1,
                failure_trace=None,
            )

    def test_taskspec_with_near_miss_roundtrip(self) -> None:
        prop = Proposal("p-9", "scout", None, "hyp", "--- a/x\n+++ b/x\n")
        verd = Verdict(
            proposal_id="p-9",
            lobe_id="scout",
            frozen_ok=True,
            passed_tests=False,
            passed_guard=False,
            score=None,
            delta=None,
            wall_s=0.2,
            failure_trace=FailureTrace(exit_code=1, failed_tests=("vague text",), stderr_tail="err"),
        )
        task = TaskSpec(
            run_id="run-1",
            epoch=1,
            round=2,
            repo_commit="abc123",
            base_diff_sha256="deadbeef",
            baseline_score=78.5724,
            target_files=("lambda/confidence.js",),
            frozen_manifest_sha256="cafebabe",
            budget_s=600,
            near_miss_traces=(NearMissTrace(proposal=prop, verdict=verd),),
        )
        self.assertEqual(TaskSpec.from_json(task.to_json()), task)


if __name__ == "__main__":
    unittest.main()
