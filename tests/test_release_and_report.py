"""Tests for the benchmark HTML explorer and the release preflight."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _load(name: str, rel: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


class _Collector(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.tags: list[str] = []
        self.external: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.tags.append(tag)
        for key, value in attrs:
            if key in ("src", "href") and value and value.startswith(("http://", "https://", "//")):
                self.external.append(value)


def test_render_report_cli_produces_valid_html_with_all_three_domains(tmp_path: Path) -> None:
    out = tmp_path / "explorer.html"
    proc = subprocess.run(
        [sys.executable, str(ROOT / "benchmarks" / "render_report.py"), "--output", str(out)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    doc = out.read_text(encoding="utf-8")
    assert doc.lstrip().lower().startswith("<!doctype html>")
    assert doc.rstrip().endswith("</html>")

    parser = _Collector()
    parser.feed(doc)
    for tag in ("html", "head", "body", "svg"):
        assert tag in parser.tags
    assert parser.external == [], f"explorer must be zero-CDN, found {parser.external}"

    results = json.loads((ROOT / "benchmarks" / "latest_results.json").read_text(encoding="utf-8"))
    for key in ("domain_1", "domain_2", "domain_3"):
        assert results[key]["domain"] in doc
    assert "intake-floor-essentials" in doc
    assert "pricing-guard" in doc
    assert "route-matcher-guard" in doc
    assert "BLOCKED" in doc
    meta = results["meta_lobe"]
    assert f"{meta['adversarial_rejected']}/{meta['adversarial_checks']} adversarial patches rejected" in doc


def test_render_report_rejects_incomplete_results() -> None:
    render = _load("render_report", "benchmarks/render_report.py")
    try:
        render.render_html({"domain_1": {}})
    except ValueError as exc:
        assert "missing sections" in str(exc)
    else:
        raise AssertionError("expected ValueError for incomplete results")


def test_release_check_static_checks_pass() -> None:
    rc = _load("release_check", "scripts/release_check.py")
    assert rc.check_frozen_manifests().ok
    assert rc.check_pyproject().ok
    assert rc.check_license().ok


def test_release_check_detects_frozen_tamper(tmp_path: Path) -> None:
    rc = _load("release_check", "scripts/release_check.py")
    import shutil

    for domain in rc.DOMAINS:
        shutil.copytree(ROOT / domain, tmp_path / domain, ignore=shutil.ignore_patterns("__pycache__", ".git"))
    assert rc.check_frozen_manifests(tmp_path).ok
    target = tmp_path / "examples" / "route-matcher-guard" / "eval" / "score.py"
    target.write_text(target.read_text(encoding="utf-8") + "\n# tamper\n", encoding="utf-8")
    result = rc.check_frozen_manifests(tmp_path)
    assert not result.ok
    assert "hash mismatch" in result.detail

def test_release_check_changelog_and_ci_cover_all_three_domains() -> None:
    rc = _load("release_check", "scripts/release_check.py")
    assert rc.check_changelog().ok
    ci_text = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    for domain in rc.DOMAINS:
        assert domain in ci_text, f"CI missing domain verification for {domain}"
    assert "scripts/release_check.py" in ci_text
    assert (ROOT / "docs" / "LAUNCH_COPY_DRAFT.md").exists()


def test_release_check_detects_missing_changelog(tmp_path: Path) -> None:
    rc = _load("release_check", "scripts/release_check.py")
    result = rc.check_changelog(tmp_path)
    assert not result.ok
    assert "missing" in result.detail
