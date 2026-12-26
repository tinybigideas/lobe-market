"""End-to-end 2-epoch integration test of LobeMarketRunner with MockBackend."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from lobe_market.backends import MockBackend
from lobe_market.market import LobeMarketRunner
from lobe_market.policy import Policy

REPO_ROOT = Path(__file__).resolve().parent.parent


class MarketIntegrationTests(unittest.TestCase):
    def test_two_epoch_sandbox_market_run(self) -> None:
        policy = Policy.load(REPO_ROOT / "policy.json")
        with tempfile.TemporaryDirectory(prefix="lobe-market-test-") as tmp:
            run_dir = Path(tmp) / "run1"
            runner = LobeMarketRunner(
                source_repo=REPO_ROOT / "sandbox-fixture",
                policy=policy,
                backend=MockBackend(),
                run_dir=run_dir,
            )
            summary = runner.run(epochs=2, rounds_per_epoch=3)

            # 1. Valid improvement auto-promoted
            self.assertLess(summary.final_score, summary.initial_score)
            self.assertGreaterEqual(summary.epochs[0].promotions, 1)

            # 2. Invalid test patch + frozen-file tamper deterministically rejected
            self.assertGreaterEqual(summary.epochs[0].rejected_proposals, 2)
            self.assertEqual(summary.epochs[0].frozen_rejections, 1)

            # 3. Falsifier earned credit on verified break and zero credit on unverified claims
            self.assertEqual(summary.epochs[0].verified_breaks, 1)
            self.assertGreaterEqual(summary.epochs[0].unverified_claims, 1)

            # 4. Eviction + winner forking logged to evictions.jsonl and policy.json updated
            evictions = [
                json.loads(line)
                for line in (run_dir / "evictions.jsonl").read_text(encoding="utf-8").splitlines()
                if line.strip()
            ]
            self.assertEqual(len(evictions), 2)
            self.assertTrue(evictions[0]["data"]["evicted_lobe"]["lobe_id"])
            self.assertTrue(evictions[0]["data"]["replaced_by"]["probation_epochs"] == 1)
            self.assertTrue(evictions[1]["data"]["failure_traces"])

            # 5. Append-only ledger contains all 4 envelopes
            ledger_events = {
                json.loads(line)["event"]
                for line in (run_dir / "ledger.jsonl").read_text(encoding="utf-8").splitlines()
                if line.strip()
            }
            for env in ("TaskSpec", "Proposal", "Critique", "Verdict", "promotion", "epoch_end"):
                self.assertIn(env, ledger_events)

            # 6. Original sandbox-fixture was never modified
            fixture_js = (REPO_ROOT / "sandbox-fixture/lambda/confidence.js").read_text(encoding="utf-8")
            self.assertIn("keyword-ratio", fixture_js)


if __name__ == "__main__":
    unittest.main()
