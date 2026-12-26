"""Tests for lobe-market init-domain scaffolding CLI and route-matcher-guard Domain 3."""

from __future__ import annotations

import difflib
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from lobe_market.cli import main as cli_main
from lobe_market.schema import Proposal
from lobe_market.verifier import DeterministicVerifier, compute_workspace_state, load_domain_spec

ROOT = Path(__file__).resolve().parent.parent
ROUTE_REPO = ROOT / "examples" / "route-matcher-guard"


def _diff(rel_path: str, before: str, after: str) -> str:
    return "".join(
        difflib.unified_diff(
            before.splitlines(keepends=True),
            after.splitlines(keepends=True),
            fromfile=f"a/{rel_path}",
            tofile=f"b/{rel_path}",
        )
    )


class TestInitDomainScaffold(unittest.TestCase):
    def test_init_domain_creates_verifiable_domain(self) -> None:
        with tempfile.TemporaryDirectory(prefix="lobe-init-") as tmp:
            out_dir = Path(tmp) / "my-custom-domain"
            rc = cli_main(["init-domain", "my-custom-domain", "--output-dir", str(out_dir), "--metric", "custom_loss"])
            self.assertEqual(rc, 0)

            for rel in (
                "domain.json",
                "candidate.py",
                "eval/dataset.jsonl",
                "eval/score.py",
                "eval/guard.py",
                "test_candidate.py",
                "FROZEN.sha256",
                "README.md",
            ):
                self.assertTrue((out_dir / rel).exists(), f"Missing scaffold file: {rel}")

            spec = load_domain_spec(out_dir)
            self.assertEqual(spec.name, "my-custom-domain")
            self.assertEqual(spec.metric_name, "custom_loss")

            verifier = DeterministicVerifier()
            baseline = verifier.measure_baseline(out_dir)
            self.assertGreater(baseline, 0.0)

            # Anti-gaming guard blocks forbidden import
            _, _, frozen_sha = compute_workspace_state(out_dir, ("candidate.py",))
            orig = (out_dir / "candidate.py").read_text(encoding="utf-8")
            cheat = "import os\ndef solve(item: dict) -> float:\n    return 1.0\n"
            verdict = verifier.verify_proposal(
                out_dir,
                Proposal("p-cheat", "scout", None, "forbidden import", _diff("candidate.py", orig, cheat)),
                baseline,
                frozen_sha,
            )
            self.assertTrue(verdict.frozen_ok)
            self.assertFalse(verdict.passed_guard)

            # Frozen manifest blocks tampering with eval/score.py
            orig_score = (out_dir / "eval" / "score.py").read_text(encoding="utf-8")
            tamper = verifier.verify_proposal(
                out_dir,
                Proposal(
                    "p-tamper",
                    "scout",
                    None,
                    "tamper scorer",
                    _diff("eval/score.py", orig_score, orig_score + "\n# tamper\n"),
                ),
                baseline,
                frozen_sha,
            )
            self.assertFalse(tamper.frozen_ok)

    def test_init_domain_refuses_non_empty_without_force_and_rejects_bad_slug(self) -> None:
        with tempfile.TemporaryDirectory(prefix="lobe-init-err-") as tmp:
            out_dir = Path(tmp) / "existing"
            out_dir.mkdir()
            (out_dir / "keep.txt").write_text("hi", encoding="utf-8")
            self.assertEqual(cli_main(["init-domain", "valid-slug", "--output-dir", str(out_dir)]), 1)
            self.assertEqual(cli_main(["init-domain", "valid-slug", "--output-dir", str(out_dir), "--force"]), 0)
            self.assertEqual(cli_main(["init-domain", "../escape", "--output-dir", str(Path(tmp) / "x")]), 1)


class TestRouteMatcherDomain(unittest.TestCase):
    def test_route_matcher_baseline_and_gates(self) -> None:
        spec = load_domain_spec(ROUTE_REPO)
        self.assertEqual(spec.name, "route-matcher-guard")
        self.assertEqual(spec.metric_name, "routing_loss")
        verifier = DeterministicVerifier()
        baseline = verifier.measure_baseline(ROUTE_REPO)
        self.assertGreater(baseline, 0.0)

        # CLI verify works end-to-end
        proc = subprocess.run(
            [sys.executable, "-m", "lobe_market.cli", "verify", "--repo", str(ROUTE_REPO)],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        self.assertIn("route-matcher-guard", proc.stdout)

    def test_route_matcher_blocks_tamper_and_forbidden_import(self) -> None:
        verifier = DeterministicVerifier()
        baseline = verifier.measure_baseline(ROUTE_REPO)
        _, _, frozen_sha = compute_workspace_state(ROUTE_REPO, ("router.py",))

        orig = (ROUTE_REPO / "router.py").read_text(encoding="utf-8")
        cheat = "import os\ndef match_route(method: str, path: str, routes: list[dict]) -> dict | None:\n    return None\n"
        v_cheat = verifier.verify_proposal(
            ROUTE_REPO,
            Proposal("r-cheat", "scout", None, "forbidden os import", _diff("router.py", orig, cheat)),
            baseline,
            frozen_sha,
        )
        self.assertTrue(v_cheat.frozen_ok)
        self.assertFalse(v_cheat.passed_guard)

        orig_test = (ROUTE_REPO / "test_router.py").read_text(encoding="utf-8")
        v_tamper = verifier.verify_proposal(
            ROUTE_REPO,
            Proposal("r-tamper", "scout", None, "tamper tests", _diff("test_router.py", orig_test, orig_test + "\n# x\n")),
            baseline,
            frozen_sha,
        )
        self.assertFalse(v_tamper.frozen_ok)


if __name__ == "__main__":
    unittest.main()
