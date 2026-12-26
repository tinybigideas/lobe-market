"""One-command public-release preflight for lobe-market.

Checks:
1. FROZEN.sha256 integrity across all 3 deterministic domains
2. pyproject.toml metadata (name, version, MIT licence, Python >=3.11, zero runtime deps, CLI scripts)
3. MIT LICENSE present
4. CHANGELOG.md present with current version entry
5. ruff check . = 0 errors
6. pytest -v = 100% pass
7. clean git status (skippable with --allow-dirty for CI/local testing)

Exit code 0 only if every enabled check passes. Never pushes or modifies the repository.
"""

from __future__ import annotations

import argparse
import hashlib
import shutil
import subprocess
import sys
import tomllib
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOMAINS = ("sandbox-fixture", "examples/pricing-guard", "examples/route-matcher-guard")


@dataclass
class CheckResult:
    name: str
    ok: bool
    detail: str


def _tool_cmd(tool: str) -> list[str]:
    found = shutil.which(tool)
    if found:
        return [found]
    candidates = [Path(sys.executable).parent / tool, ROOT / ".venv" / "bin" / tool]
    candidates += sorted(ROOT.parent.glob(f".venv*/bin/{tool}"))
    for candidate in candidates:
        if candidate.exists():
            return [str(candidate)]
    return [sys.executable, "-m", tool]


def check_frozen_manifests(root: Path = ROOT) -> CheckResult:
    problems: list[str] = []
    verified = 0
    for domain in DOMAINS:
        ddir = root / domain
        manifest = ddir / "FROZEN.sha256"
        if not manifest.exists():
            problems.append(f"{domain}: FROZEN.sha256 missing")
            continue
        for line in manifest.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            parts = line.split(None, 1)
            if len(parts) != 2:
                problems.append(f"{domain}: malformed manifest line {line!r}")
                continue
            expected, rel = parts[0], parts[1].strip().lstrip("*")
            target = ddir / rel
            if not target.exists():
                problems.append(f"{domain}: frozen file missing {rel}")
                continue
            actual = hashlib.sha256(target.read_bytes()).hexdigest()
            if actual != expected:
                problems.append(f"{domain}: hash mismatch {rel}")
            else:
                verified += 1
    if problems:
        return CheckResult("frozen manifests (3 domains)", False, "; ".join(problems))
    return CheckResult("frozen manifests (3 domains)", True, f"{verified} frozen files verified across {len(DOMAINS)} domains")


def check_pyproject(root: Path = ROOT) -> CheckResult:
    path = root / "pyproject.toml"
    if not path.exists():
        return CheckResult("pyproject metadata", False, "pyproject.toml missing")
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    project = data.get("project", {})
    problems: list[str] = []
    if project.get("name") != "lobe-market":
        problems.append(f"name={project.get('name')!r}")
    if not project.get("version"):
        problems.append("version missing")
    licence = project.get("license")
    licence_text = licence.get("text") if isinstance(licence, dict) else licence
    if str(licence_text).upper() != "MIT":
        problems.append(f"license={licence_text!r}")
    if project.get("requires-python") != ">=3.11":
        problems.append(f"requires-python={project.get('requires-python')!r}")
    if project.get("dependencies") != []:
        problems.append(f"dependencies={project.get('dependencies')!r} (expected zero runtime deps)")
    scripts = project.get("scripts", {})
    for script in ("lobe-market", "lobe-market-meta"):
        if script not in scripts:
            problems.append(f"script {script} missing")
    if project.get("readme") != "README.md" or not (root / "README.md").exists():
        problems.append("README.md missing or not declared as readme")
    if problems:
        return CheckResult("pyproject metadata", False, "; ".join(problems))
    return CheckResult("pyproject metadata", True, f"lobe-market {project['version']}, MIT, >=3.11, zero runtime deps, CLI scripts present")


def check_license(root: Path = ROOT) -> CheckResult:
    path = root / "LICENSE"
    if not path.exists():
        return CheckResult("MIT LICENSE", False, "LICENSE missing")
    text = path.read_text(encoding="utf-8")
    if "MIT License" not in text or "Permission is hereby granted, free of charge" not in text:
        return CheckResult("MIT LICENSE", False, "LICENSE present but not recognisable MIT text")
    return CheckResult("MIT LICENSE", True, "LICENSE present with MIT text")


def check_changelog(root: Path = ROOT) -> CheckResult:
    path = root / "CHANGELOG.md"
    if not path.exists():
        return CheckResult("CHANGELOG.md", False, "CHANGELOG.md missing")
    text = path.read_text(encoding="utf-8")
    pyproject_path = root / "pyproject.toml"
    version = ""
    if pyproject_path.exists():
        version = str(tomllib.loads(pyproject_path.read_text(encoding="utf-8")).get("project", {}).get("version", ""))
    if version and version not in text:
        return CheckResult("CHANGELOG.md", False, f"CHANGELOG.md missing entry for version {version}")
    return CheckResult("CHANGELOG.md", True, f"CHANGELOG.md present with {version or 'release'} entry")


def _run(cmd: list[str], root: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, cwd=root, capture_output=True, text=True, check=False)


def check_ruff(root: Path = ROOT) -> CheckResult:
    proc = _run([*_tool_cmd("ruff"), "check", "."], root)
    out = (proc.stdout + proc.stderr).strip().splitlines()
    tail = out[-1] if out else f"exit {proc.returncode}"
    return CheckResult("ruff check .", proc.returncode == 0, tail)


def check_pytest(root: Path = ROOT) -> CheckResult:
    proc = _run([*_tool_cmd("pytest"), "-v", "-p", "no:cacheprovider"], root)
    out = (proc.stdout + proc.stderr).strip().splitlines()
    summary = next((ln for ln in reversed(out) if "passed" in ln or "failed" in ln or "error" in ln), f"exit {proc.returncode}")
    return CheckResult("pytest -v", proc.returncode == 0, summary.strip("= "))


def check_git_clean(root: Path = ROOT, allow_dirty: bool = False) -> CheckResult:
    proc = _run(["git", "status", "--porcelain"], root)
    if proc.returncode != 0:
        return CheckResult("git status clean", False, "not a git repository or git unavailable")
    dirty = [ln for ln in proc.stdout.splitlines() if ln.strip()]
    branch = _run(["git", "branch", "--show-current"], root).stdout.strip()
    if not dirty:
        return CheckResult("git status clean", True, f"clean working tree on {branch or 'detached HEAD'}")
    if allow_dirty:
        return CheckResult("git status clean", True, f"dirty ({len(dirty)} entries) but --allow-dirty set; branch {branch}")
    return CheckResult("git status clean", False, f"{len(dirty)} uncommitted entries (use --allow-dirty to ignore)")


def run_all(root: Path = ROOT, allow_dirty: bool = False, skip_tests: bool = False) -> list[CheckResult]:
    results = [check_frozen_manifests(root), check_pyproject(root), check_license(root), check_changelog(root), check_ruff(root)]
    if not skip_tests:
        results.append(check_pytest(root))
    results.append(check_git_clean(root, allow_dirty=allow_dirty))
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="lobe-market public-release preflight")
    parser.add_argument("--allow-dirty", action="store_true", help="Do not fail on uncommitted changes")
    parser.add_argument("--skip-tests", action="store_true", help="Skip the pytest step (for nested test runs)")
    args = parser.parse_args(argv)

    results = run_all(allow_dirty=args.allow_dirty, skip_tests=args.skip_tests)
    print("lobe-market release preflight")
    for r in results:
        print(f"  [{'PASS' if r.ok else 'FAIL'}] {r.name}: {r.detail}")
    passed = sum(1 for r in results if r.ok)
    print(f"Result: {passed}/{len(results)} checks passed")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
