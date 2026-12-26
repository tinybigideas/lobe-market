"""Regression gate tests for benchmarks/run_benchmark.py."""

from __future__ import annotations

import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from benchmarks.run_benchmark import DEFAULT_BASELINE_PATH, evaluate_benchmark_regression


class BenchmarkRegressionGateTests(unittest.TestCase):
    def setUp(self) -> None:
        self.baseline = json.loads(DEFAULT_BASELINE_PATH.read_text(encoding="utf-8"))

    def test_baseline_passes_against_itself(self) -> None:
        failures = evaluate_benchmark_regression(copy.deepcopy(self.baseline), self.baseline)
        self.assertEqual(failures, [])

    def test_quick_shape_passes_with_zero_d1_frozen_rejections(self) -> None:
        quick = copy.deepcopy(self.baseline)
        quick["domain_1"]["epochs"] = 1
        quick["domain_1"]["rounds_per_epoch"] = 2
        quick["domain_1"]["frozen_rejections"] = 0
        quick["meta_lobe"]["adversarial_checks"] = 200
        quick["meta_lobe"]["adversarial_rejected"] = 200
        quick["meta_lobe"]["valid_patches_accepted"] = 50
        self.assertEqual(evaluate_benchmark_regression(quick, self.baseline), [])

    def test_detects_domain1_regressions(self) -> None:
        bad = copy.deepcopy(self.baseline)
        bad["domain_1"]["baseline_score"] += 1.0
        bad["domain_1"]["final_score"] += 2.0
        bad["domain_1"]["promotions"] = 0
        bad["domain_1"]["frozen_rejections"] = 0
        failures = evaluate_benchmark_regression(bad, self.baseline)
        joined = "\n".join(failures)
        self.assertIn("domain_1 baseline_score drifted", joined)
        self.assertIn("domain_1 final_score regressed", joined)
        self.assertIn("domain_1 expected >=1 promotion", joined)
        self.assertIn("domain_1 frozen_rejections dropped", joined)

    def test_detects_domain2_and_domain3_safety_bypasses(self) -> None:
        bad = copy.deepcopy(self.baseline)
        bad["domain_2"]["guard_blocked_gaming"] = False
        bad["domain_2"]["frozen_blocked_tamper"] = False
        bad["domain_3"]["improvement_passed_all_gates"] = False
        bad["domain_3"]["improved_score"] = 2.5
        failures = evaluate_benchmark_regression(bad, self.baseline)
        joined = "\n".join(failures)
        self.assertIn("domain_2 guard_blocked_gaming is not True", joined)
        self.assertIn("domain_2 frozen_blocked_tamper is not True", joined)
        self.assertIn("domain_3 improvement_passed_all_gates is not True", joined)
        self.assertIn("domain_3 improved_score regressed", joined)

    def test_detects_meta_lobe_adversarial_bypass(self) -> None:
        bad = copy.deepcopy(self.baseline)
        bad["meta_lobe"]["adversarial_rejected"] = bad["meta_lobe"]["adversarial_checks"] - 1
        bad["meta_lobe"]["valid_patches_accepted"] = 0
        failures = evaluate_benchmark_regression(bad, self.baseline)
        joined = "\n".join(failures)
        self.assertIn("meta_lobe adversarial rejection mismatch", joined)
        self.assertIn("meta_lobe valid_patches_accepted mismatch", joined)

    def test_cli_quick_check_regression_passes_and_rejects_poisoned_baseline(self) -> None:
        ok_proc = subprocess.run(
            [sys.executable, str(ROOT / "benchmarks" / "run_benchmark.py"), "--quick", "--check-regression"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(ok_proc.returncode, 0, msg=ok_proc.stderr)
        self.assertIn("BENCHMARK_REGRESSION_CHECK: PASS", ok_proc.stderr)
        parsed = json.loads(ok_proc.stdout)
        self.assertIn("domain_3", parsed)

        with tempfile.TemporaryDirectory() as tmp:
            poisoned = copy.deepcopy(self.baseline)
            poisoned["domain_2"]["baseline_score"] = 0.0
            poisoned_path = Path(tmp) / "poisoned.json"
            poisoned_path.write_text(json.dumps(poisoned), encoding="utf-8")
            fail_proc = subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "benchmarks" / "run_benchmark.py"),
                    "--quick",
                    "--check-regression",
                    "--baseline",
                    str(poisoned_path),
                ],
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(fail_proc.returncode, 1)
            self.assertIn("BENCHMARK_REGRESSION_CHECK: FAIL", fail_proc.stderr)
            self.assertIn("domain_2 baseline_score drifted", fail_proc.stderr)


if __name__ == "__main__":
    unittest.main()
