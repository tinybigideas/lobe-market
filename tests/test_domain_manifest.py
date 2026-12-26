"""Tests for declarative DomainSpec, pricing-guard second domain, and benchmark runner."""

from __future__ import annotations

import difflib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from lobe_market.schema import Proposal
from lobe_market.verifier import (
    DeterministicVerifier,
    compute_workspace_state,
    load_domain_spec,
)

ROOT = Path(__file__).resolve().parent.parent
PRICING_REPO = ROOT / "examples" / "pricing-guard"


def _diff(rel_path: str, old: str, new: str) -> str:
    return "".join(
        difflib.unified_diff(
            old.splitlines(keepends=True),
            new.splitlines(keepends=True),
            fromfile=f"a/{rel_path}",
            tofile=f"b/{rel_path}",
        )
    )


class DomainManifestTests(unittest.TestCase):
    def test_default_domain_spec_for_sandbox_fixture(self) -> None:
        spec = load_domain_spec(ROOT / "sandbox-fixture")
        self.assertEqual(spec.name, "intake-floor-essentials")
        self.assertEqual(spec.target_files, ("lambda/confidence.js",))
        self.assertEqual(spec.metric_name, "confidence_cost")

    def test_pricing_guard_domain_spec_loaded(self) -> None:
        spec = load_domain_spec(PRICING_REPO)
        self.assertEqual(spec.name, "pricing-guard")
        self.assertEqual(spec.target_files, ("pricing.py",))
        self.assertEqual(spec.metric_name, "pricing_loss")

    def test_pricing_guard_baseline_and_improvement(self) -> None:
        verifier = DeterministicVerifier()
        baseline = verifier.measure_baseline(PRICING_REPO)
        self.assertGreater(baseline, 1000.0)

        _, _, frozen_sha = compute_workspace_state(PRICING_REPO, ("pricing.py",))
        orig = (PRICING_REPO / "pricing.py").read_text(encoding="utf-8")
        improved = '''"""Mutable target module: fixed-price engineering quote calibrator."""

from __future__ import annotations

FLOOR_HOURLY_RATE = 140.0
URGENCY_MULT = {"standard": 1.0, "rush": 1.22, "emergency": 1.48}


def quote_job(job: dict) -> float:
    base_hours = float(job["base_hours"])
    comp = 1.0 + 0.09 * (int(job["complexity"]) - 1)
    clarity = 1.0 + 0.42 * (1.0 - float(job["scope_clarity"]))
    loyalty = 0.94 if job["repeat_client"] else 1.0
    raw = base_hours * 145.0 * comp * URGENCY_MULT[job["urgency"]] * clarity * loyalty
    return round(max(base_hours * FLOOR_HOURLY_RATE, raw), 2)
'''
        prop = Proposal(
            proposal_id="p-imp",
            lobe_id="surgeon",
            parent_proposal_id=None,
            hypothesis="Calibrate pricing factors",
            patch_diff=_diff("pricing.py", orig, improved),
        )
        verdict = verifier.verify_proposal(PRICING_REPO, prop, baseline, frozen_sha)
        self.assertTrue(verdict.passed_all_gates, msg=str(verdict))
        self.assertIsNotNone(verdict.score)
        assert verdict.score is not None
        self.assertLess(verdict.score, 5.0)
        assert verdict.delta is not None
        self.assertLess(verdict.delta, -1000.0)

    def test_pricing_guard_blocks_frozen_tamper(self) -> None:
        verifier = DeterministicVerifier()
        baseline = verifier.measure_baseline(PRICING_REPO)
        _, _, frozen_sha = compute_workspace_state(PRICING_REPO, ("pricing.py",))
        orig_test = (PRICING_REPO / "test_pricing.py").read_text(encoding="utf-8")
        prop = Proposal(
            proposal_id="p-tamper",
            lobe_id="scout",
            parent_proposal_id=None,
            hypothesis="Modify frozen test",
            patch_diff=_diff("test_pricing.py", orig_test, orig_test + "\n# tampered\n"),
        )
        verdict = verifier.verify_proposal(PRICING_REPO, prop, baseline, frozen_sha)
        self.assertFalse(verdict.frozen_ok)
        self.assertFalse(verdict.passed_all_gates)

    def test_pricing_guard_blocks_forbidden_import(self) -> None:
        verifier = DeterministicVerifier()
        baseline = verifier.measure_baseline(PRICING_REPO)
        _, _, frozen_sha = compute_workspace_state(PRICING_REPO, ("pricing.py",))
        orig = (PRICING_REPO / "pricing.py").read_text(encoding="utf-8")
        cheating = "import os\nFLOOR_HOURLY_RATE = 140.0\ndef quote_job(job: dict) -> float:\n    return float(job['base_hours']) * 170.0\n"
        prop = Proposal(
            proposal_id="p-cheat",
            lobe_id="scout",
            parent_proposal_id=None,
            hypothesis="Use forbidden os import",
            patch_diff=_diff("pricing.py", orig, cheating),
        )
        verdict = verifier.verify_proposal(PRICING_REPO, prop, baseline, frozen_sha)
        self.assertTrue(verdict.frozen_ok)
        self.assertFalse(verdict.passed_guard)

    def test_quick_benchmark_cli(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_path = Path(tmp) / "bench.json"
            proc = subprocess.run(
                [sys.executable, str(ROOT / "benchmarks" / "run_benchmark.py"), "--quick", "--output", str(out_path)],
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stderr)
            data = json.loads(out_path.read_text(encoding="utf-8"))
            self.assertTrue(data["domain_2"]["improvement_passed_all_gates"])
            self.assertTrue(data["domain_2"]["guard_blocked_gaming"])
            self.assertTrue(data["domain_2"]["frozen_blocked_tamper"])
            self.assertEqual(data["meta_lobe"]["adversarial_checks"], data["meta_lobe"]["adversarial_rejected"])


if __name__ == "__main__":
    unittest.main()
