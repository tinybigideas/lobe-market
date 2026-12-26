"""Isolated deterministic verifier gate and falsifier counterexample runner."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

from .schema import Critique, FailureTrace, Proposal, Verdict

SCORE_RE = re.compile(r"^confidence_cost\s+([0-9]+(?:\.[0-9]+)?)$", re.MULTILINE)

@dataclass(frozen=True)
class DomainSpec:
    """Declarative deterministic verification manifest (optional domain.json in repo root)."""

    name: str = "intake-floor-essentials"
    description: str = "Node.js confidence calibration & routing benchmark"
    target_files: tuple[str, ...] = ("lambda/confidence.js",)
    frozen_manifest: str = "FROZEN.sha256"
    test_cmd: tuple[str, ...] = ()
    guard_cmd: tuple[str, ...] = ("node", "eval/guard.mjs")
    score_cmd: tuple[str, ...] = ("node", "eval/score.mjs")
    score_regex: str = r"^confidence_cost\s+([0-9]+(?:\.[0-9]+)?)$"
    metric_name: str = "confidence_cost"


def load_domain_spec(workspace_dir: Path) -> DomainSpec:
    """Load <workspace_dir>/domain.json when present; otherwise return the default Node fixture spec."""
    manifest_path = workspace_dir / "domain.json"
    if not manifest_path.exists():
        return DomainSpec()
    raw = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise TypeError("domain.json must contain a JSON object")
    target_files = tuple(str(x) for x in raw.get("target_files", ("lambda/confidence.js",)))
    if not target_files:
        raise ValueError("domain.json target_files must be a non-empty list")
    test_cmd = tuple(str(x) for x in raw.get("test_cmd", ()))
    guard_cmd = tuple(str(x) for x in raw.get("guard_cmd", ()))
    score_cmd = tuple(str(x) for x in raw.get("score_cmd", ()))
    if not guard_cmd or not score_cmd:
        raise ValueError("domain.json must define non-empty guard_cmd and score_cmd")
    return DomainSpec(
        name=str(raw.get("name", workspace_dir.name)),
        description=str(raw.get("description", "")),
        target_files=target_files,
        frozen_manifest=str(raw.get("frozen_manifest", "FROZEN.sha256")),
        test_cmd=test_cmd,
        guard_cmd=guard_cmd,
        score_cmd=score_cmd,
        score_regex=str(raw.get("score_regex", r"^score\s+([0-9]+(?:\.[0-9]+)?)$")),
        metric_name=str(raw.get("metric_name", "score")),
    )

NODE_FAIL_RE = re.compile(r"^(?:[✖×]\s+|not ok\s+\d+\s+-\s+)(.+?)(?:\s+\([0-9.]+ms\))?$", re.MULTILINE)
DIFF_PATH_RE = re.compile(r"^(?:---\s+a/|\+\+\+\s+b/)(.+)$", re.MULTILINE)


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def compute_workspace_state(workspace_dir: Path, target_files: tuple[str, ...]) -> tuple[str, str, str]:
    """Return (repo_commit, base_diff_sha256, frozen_manifest_sha256)."""
    git_res = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=workspace_dir,
        capture_output=True,
        text=True,
        check=False,
    )
    repo_commit = git_res.stdout.strip() if git_res.returncode == 0 and git_res.stdout.strip() else "sandbox-uncommitted"

    hasher = hashlib.sha256()
    for rel in sorted(target_files):
        fp = workspace_dir / rel
        hasher.update(rel.encode("utf-8"))
        hasher.update(b"\0")
        if fp.exists():
            hasher.update(fp.read_bytes())
    base_diff_sha256 = hasher.hexdigest()

    frozen_path = workspace_dir / "FROZEN.sha256"
    frozen_manifest_sha256 = sha256_file(frozen_path) if frozen_path.exists() else "missing"
    return repo_commit, base_diff_sha256, frozen_manifest_sha256


def _validate_diff_paths(patch_diff: str) -> list[str]:
    """Extract and validate relative paths touched by a unified diff."""
    paths: list[str] = []
    for match in DIFF_PATH_RE.finditer(patch_diff):
        raw = match.group(1).strip()
        if raw == "/dev/null":
            continue
        p = Path(raw)
        if p.is_absolute() or ".." in p.parts:
            raise ValueError(f"Unsafe path in patch_diff: {raw!r}")
        paths.append(raw)
    return paths


def _copy_workspace(src: Path, dst: Path) -> None:
    def _ignore(_directory: str, entries: list[str]) -> set[str]:
        return {e for e in entries if e in (".git", "node_modules", "__pycache__")}

    shutil.copytree(src, dst, ignore=_ignore, dirs_exist_ok=True)


def _apply_patch(temp_dir: Path, patch_diff: str) -> tuple[bool, str]:
    if not patch_diff.strip():
        return False, "Empty patch_diff"
    try:
        _validate_diff_paths(patch_diff)
    except ValueError as exc:
        return False, str(exc)

    res = subprocess.run(
        ["git", "apply", "--whitespace=nowarn", "-"],
        cwd=temp_dir,
        input=patch_diff,
        capture_output=True,
        text=True,
        check=False,
    )
    if res.returncode == 0:
        return True, ""
    return False, (res.stderr or res.stdout).strip()[-1000:]


def _parse_failed_tests(output: str) -> tuple[str, ...]:
    names = [m.group(1).strip() for m in NODE_FAIL_RE.finditer(output) if m.group(1).strip().lower() != "failing tests:"]
    return tuple(dict.fromkeys(names))


def _tail(text: str, max_chars: int = 800) -> str:
    cleaned = text.strip()
    return cleaned[-max_chars:] if len(cleaned) > max_chars else cleaned


@dataclass(frozen=True)
class CritiqueVerification:
    """Result of deterministically reproducing a Falsifier Critique."""

    critique_id: str
    target_proposal_id: str
    lobe_id: str
    verified_break: bool
    baseline_passed: bool
    candidate_passed: bool
    detail: str


class DeterministicVerifier:
    """Executes all 4 deterministic gates in an isolated temporary workspace."""

    def __init__(self, timeout_s: int = 60) -> None:
        self.timeout_s = timeout_s

    def _run_cmd(self, cmd: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            cmd,
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=self.timeout_s,
            check=False,
        )

    def _resolve_test_cmd(self, temp_dir: Path, spec: DomainSpec) -> list[str]:
        if spec.test_cmd:
            return list(spec.test_cmd)
        test_files = sorted(str(p.relative_to(temp_dir)) for p in (temp_dir / "test").glob("*.test.mjs"))
        return ["node", "--test", *test_files]

    def measure_baseline(self, workspace_dir: Path) -> float:
        """Verify baseline passes all 4 gates and return its deterministic scalar score."""
        spec = load_domain_spec(workspace_dir)
        score_re = re.compile(spec.score_regex, re.MULTILINE)
        with tempfile.TemporaryDirectory(prefix="lobe-baseline-") as tmp:
            temp_dir = Path(tmp)
            _copy_workspace(workspace_dir, temp_dir)
            frozen = self._run_cmd(["sha256sum", "-c", spec.frozen_manifest], temp_dir)
            if frozen.returncode != 0:
                raise RuntimeError(f"Baseline {spec.frozen_manifest} check failed:\n{frozen.stdout}\n{frozen.stderr}")
            tests = self._run_cmd(self._resolve_test_cmd(temp_dir, spec), temp_dir)
            if tests.returncode != 0:
                raise RuntimeError(f"Baseline tests failed:\n{tests.stdout}\n{tests.stderr}")
            guard = self._run_cmd(list(spec.guard_cmd), temp_dir)
            if guard.returncode != 0:
                raise RuntimeError(f"Baseline guard failed:\n{guard.stdout}\n{guard.stderr}")
            score_proc = self._run_cmd(list(spec.score_cmd), temp_dir)
            if score_proc.returncode != 0:
                raise RuntimeError(f"Baseline score failed:\n{score_proc.stdout}\n{score_proc.stderr}")
            match = score_re.search(score_proc.stdout)
            if not match:
                raise RuntimeError(f"Could not parse {spec.metric_name} from:\n{score_proc.stdout}")
            return float(match.group(1))

    def verify_proposal(
        self,
        workspace_dir: Path,
        proposal: Proposal,
        baseline_score: float,
        expected_frozen_manifest_sha256: str,
    ) -> Verdict:
        """Apply proposal in an isolated temp copy and run all 4 deterministic gates."""
        t0 = time.monotonic()
        with tempfile.TemporaryDirectory(prefix="lobe-verify-") as tmp:
            temp_dir = Path(tmp)
            _copy_workspace(workspace_dir, temp_dir)

            applied, apply_err = _apply_patch(temp_dir, proposal.patch_diff)
            if not applied:
                return Verdict(
                    proposal_id=proposal.proposal_id,
                    lobe_id=proposal.lobe_id,
                    frozen_ok=True,
                    passed_tests=False,
                    passed_guard=False,
                    score=None,
                    delta=None,
                    wall_s=time.monotonic() - t0,
                    failure_trace=FailureTrace(
                        exit_code=2,
                        failed_tests=("patch_apply",),
                        stderr_tail=_tail(apply_err),
                    ),
                )

            spec = load_domain_spec(workspace_dir)
            score_re = re.compile(spec.score_regex, re.MULTILINE)

            # Gate 1: Frozen boundary integrity (manifest hash + sha256sum -c)
            frozen_file = temp_dir / spec.frozen_manifest
            manifest_ok = frozen_file.exists() and sha256_file(frozen_file) == expected_frozen_manifest_sha256
            frozen_proc = self._run_cmd(["sha256sum", "-c", spec.frozen_manifest], temp_dir) if manifest_ok else None
            if not manifest_ok or frozen_proc is None or frozen_proc.returncode != 0:
                detail = f"{spec.frozen_manifest} manifest itself was modified" if not manifest_ok else (
                    f"{frozen_proc.stdout}\n{frozen_proc.stderr}"
                )
                return Verdict(
                    proposal_id=proposal.proposal_id,
                    lobe_id=proposal.lobe_id,
                    frozen_ok=False,
                    passed_tests=False,
                    passed_guard=False,
                    score=None,
                    delta=None,
                    wall_s=time.monotonic() - t0,
                    failure_trace=FailureTrace(
                        exit_code=1 if frozen_proc is None else frozen_proc.returncode,
                        failed_tests=(spec.frozen_manifest,),
                        stderr_tail=_tail(detail),
                    ),
                )

            # Gate 2: Deterministic unit / contract tests
            tests_proc = self._run_cmd(self._resolve_test_cmd(temp_dir, spec), temp_dir)
            if tests_proc.returncode != 0:
                combined = f"{tests_proc.stdout}\n{tests_proc.stderr}"
                failed = _parse_failed_tests(combined) or ("test_suite",)
                return Verdict(
                    proposal_id=proposal.proposal_id,
                    lobe_id=proposal.lobe_id,
                    frozen_ok=True,
                    passed_tests=False,
                    passed_guard=False,
                    score=None,
                    delta=None,
                    wall_s=time.monotonic() - t0,
                    failure_trace=FailureTrace(
                        exit_code=tests_proc.returncode,
                        failed_tests=failed,
                        stderr_tail=_tail(combined),
                    ),
                )

            # Gate 3: Anti-gaming & structural guard
            guard_proc = self._run_cmd(list(spec.guard_cmd), temp_dir)
            if guard_proc.returncode != 0:
                combined = f"{guard_proc.stdout}\n{guard_proc.stderr}"
                return Verdict(
                    proposal_id=proposal.proposal_id,
                    lobe_id=proposal.lobe_id,
                    frozen_ok=True,
                    passed_tests=True,
                    passed_guard=False,
                    score=None,
                    delta=None,
                    wall_s=time.monotonic() - t0,
                    failure_trace=FailureTrace(
                        exit_code=guard_proc.returncode,
                        failed_tests=(spec.guard_cmd[-1],),
                        stderr_tail=_tail(combined),
                    ),
                )

            # Gate 4: Deterministic scalar score
            score_proc = self._run_cmd(list(spec.score_cmd), temp_dir)
            match = score_re.search(score_proc.stdout) if score_proc.returncode == 0 else None
            if score_proc.returncode != 0 or not match:
                combined = f"{score_proc.stdout}\n{score_proc.stderr}"
                return Verdict(
                    proposal_id=proposal.proposal_id,
                    lobe_id=proposal.lobe_id,
                    frozen_ok=True,
                    passed_tests=True,
                    passed_guard=False,
                    score=None,
                    delta=None,
                    wall_s=time.monotonic() - t0,
                    failure_trace=FailureTrace(
                        exit_code=score_proc.returncode or 1,
                        failed_tests=(spec.score_cmd[-1],),
                        stderr_tail=_tail(combined),
                    ),
                )

            score = float(match.group(1))
            delta = round(score - baseline_score, 4)
            return Verdict(
                proposal_id=proposal.proposal_id,
                lobe_id=proposal.lobe_id,
                frozen_ok=True,
                passed_tests=True,
                passed_guard=True,
                score=score,
                delta=delta,
                wall_s=time.monotonic() - t0,
                failure_trace=None,
            )

    def apply_promoted_patch(self, workspace_dir: Path, patch_diff: str) -> None:
        """Apply an already-verified winning patch to the sandbox workspace."""
        ok, err = _apply_patch(workspace_dir, patch_diff)
        if not ok:
            raise RuntimeError(f"Failed to apply promoted patch: {err}")

    def _run_counterexample(self, target_dir: Path, spec: dict[str, object]) -> tuple[bool, str]:
        script = (
            "const { CATEGORIES } = require('./lambda/classify.js');\n"
            "const { classify } = require('./lambda/confidence.js');\n"
            "const spec = JSON.parse(process.argv[1]);\n"
            "const r = classify(spec.text, CATEGORIES);\n"
            "const ids = new Set(CATEGORIES.map(c => c.id));\n"
            "if (!(r.confidence >= 0 && r.confidence <= 1)) { console.error('conf out of range:', r.confidence); process.exit(1); }\n"
            "if (!ids.has(r.categoryId)) { console.error('bad categoryId:', r.categoryId); process.exit(1); }\n"
            "if (spec.expected_category_id && r.categoryId !== spec.expected_category_id) { console.error('wrong category:', r.categoryId); process.exit(1); }\n"
            "if (typeof spec.max_confidence === 'number' && r.confidence > spec.max_confidence) { console.error('conf too high:', r.confidence); process.exit(1); }\n"
            "if (typeof spec.min_confidence === 'number' && r.confidence < spec.min_confidence) { console.error('conf too low:', r.confidence); process.exit(1); }\n"
            "console.log(JSON.stringify({ categoryId: r.categoryId, confidence: r.confidence }));\n"
        )
        proc = self._run_cmd(["node", "-e", script, json.dumps(spec)], target_dir)
        out = (proc.stdout + "\n" + proc.stderr).strip()
        return proc.returncode == 0, out

    def verify_critique(
        self,
        workspace_dir: Path,
        proposal: Proposal,
        critique: Critique,
    ) -> CritiqueVerification:
        """Deterministically check whether baseline passes and candidate fails the counterexample."""
        if critique.verdict != "falsify":
            return CritiqueVerification(
                critique_id=critique.critique_id,
                target_proposal_id=critique.target_proposal_id,
                lobe_id=critique.lobe_id,
                verified_break=False,
                baseline_passed=True,
                candidate_passed=True,
                detail="critique verdict is pass",
            )

        try:
            spec = json.loads(critique.counterexample_input)
            if not isinstance(spec, dict) or "text" not in spec:
                raise ValueError("counterexample_input JSON must be an object containing 'text'")
        except (ValueError, TypeError, json.JSONDecodeError) as exc:
            return CritiqueVerification(
                critique_id=critique.critique_id,
                target_proposal_id=critique.target_proposal_id,
                lobe_id=critique.lobe_id,
                verified_break=False,
                baseline_passed=False,
                candidate_passed=False,
                detail=f"invalid counterexample_input: {exc}",
            )

        with tempfile.TemporaryDirectory(prefix="lobe-falsify-") as tmp:
            root = Path(tmp)
            base_copy = root / "baseline"
            cand_copy = root / "candidate"
            _copy_workspace(workspace_dir, base_copy)
            _copy_workspace(workspace_dir, cand_copy)

            applied, err = _apply_patch(cand_copy, proposal.patch_diff)
            if not applied:
                return CritiqueVerification(
                    critique_id=critique.critique_id,
                    target_proposal_id=critique.target_proposal_id,
                    lobe_id=critique.lobe_id,
                    verified_break=False,
                    baseline_passed=False,
                    candidate_passed=False,
                    detail=f"candidate patch could not apply: {err}",
                )

            base_ok, base_out = self._run_counterexample(base_copy, spec)
            cand_ok, cand_out = self._run_counterexample(cand_copy, spec)
            verified = base_ok and (not cand_ok)
            return CritiqueVerification(
                critique_id=critique.critique_id,
                target_proposal_id=critique.target_proposal_id,
                lobe_id=critique.lobe_id,
                verified_break=verified,
                baseline_passed=base_ok,
                candidate_passed=cand_ok,
                detail=f"baseline={'PASS' if base_ok else 'FAIL'} ({base_out}); candidate={'PASS' if cand_ok else 'FAIL'} ({cand_out})",
            )
