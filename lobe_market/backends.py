"""LLM backends for Lobe Market: real local Ollama HTTP API + deterministic MockBackend."""

from __future__ import annotations

import difflib
import json
import re
import urllib.error
import urllib.request
from pathlib import Path
from typing import Protocol

from .policy import LobeConfig
from .schema import TaskSpec


class LobeBackend(Protocol):
    """Interface shared by OllamaBackend and MockBackend."""

    def generate_patch(
        self,
        lobe: LobeConfig,
        task: TaskSpec,
        workspace_dir: Path,
        prompt: str,
    ) -> tuple[str, str]:
        """Return (hypothesis, unified_diff)."""
        ...

    def generate_critique(
        self,
        lobe: LobeConfig,
        task: TaskSpec,
        workspace_dir: Path,
        target_proposal_id: str,
        target_patch_diff: str,
        prompt: str,
    ) -> tuple[str, str, str]:
        """Return (verdict ['pass'|'falsify'], counterexample_input_json, predicted_failure_mode)."""
        ...


DIFF_BLOCK_RE = re.compile(r"```(?:diff|patch)?\n(.*?)```", re.DOTALL)


def _extract_unified_diff(text: str) -> str:
    match = DIFF_BLOCK_RE.search(text)
    candidate = match.group(1) if match else text
    lines = candidate.splitlines()
    start = next((i for i, ln in enumerate(lines) if ln.startswith("--- ")), None)
    if start is None:
        return candidate.strip() + ("\n" if candidate.strip() else "")
    return "\n".join(lines[start:]).rstrip() + "\n"


def _make_unified_diff(rel_path: str, old_text: str, new_text: str) -> str:
    diff_lines = difflib.unified_diff(
        old_text.splitlines(keepends=True),
        new_text.splitlines(keepends=True),
        fromfile=f"a/{rel_path}",
        tofile=f"b/{rel_path}",
    )
    return "".join(diff_lines)


class OllamaBackend:
    """Real local Ollama HTTP API backend (works on CT-PC 30 GB and 128 GB rig)."""

    def __init__(
        self,
        base_url: str = "http://127.0.0.1:11434",
        *,
        num_ctx: int | None = None,
        num_predict: int | None = None,
        seed: int | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.num_ctx = num_ctx
        self.num_predict = num_predict
        self.seed = seed
        # Per-call telemetry (model, wall time, token counts, errors) for ledger/timing analysis.
        self.call_log: list[dict[str, object]] = []

    def _generate(self, model: str, prompt: str, temperature: float, timeout_s: int) -> str:
        import time as _time

        options: dict[str, object] = {"temperature": temperature}
        if self.num_ctx is not None:
            options["num_ctx"] = self.num_ctx
        if self.num_predict is not None:
            options["num_predict"] = self.num_predict
        if self.seed is not None:
            options["seed"] = self.seed
        body = json.dumps(
            {
                "model": model,
                "prompt": prompt,
                "stream": False,
                "options": options,
            }
        ).encode("utf-8")
        t0 = _time.monotonic()
        req = urllib.request.Request(
            f"{self.base_url}/api/generate",
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout_s) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
            # A timed-out or failed lobe call is recorded as an empty reply (rejected by the
            # verifier as an empty patch) instead of aborting the whole market run.
            self.call_log.append(
                {"model": model, "wall_s": round(_time.monotonic() - t0, 2), "error": repr(exc)}
            )
            return ""
        self.call_log.append(
            {
                "model": model,
                "wall_s": round(_time.monotonic() - t0, 2),
                "prompt_eval_count": payload.get("prompt_eval_count"),
                "eval_count": payload.get("eval_count"),
                "done_reason": payload.get("done_reason"),
                "num_ctx": self.num_ctx,
                "num_predict": self.num_predict,
                "error": None,
            }
        )
        return str(payload.get("response", ""))

    def generate_patch(
        self,
        lobe: LobeConfig,
        task: TaskSpec,
        workspace_dir: Path,
        prompt: str,
    ) -> tuple[str, str]:
        raw = self._generate(lobe.model, prompt, lobe.temperature, lobe.timeout_s)
        hypothesis = f"{lobe.lobe_id} ({lobe.model}) patch for epoch {task.epoch} round {task.round}"
        for line in raw.splitlines():
            if line.lower().startswith("hypothesis:"):
                hypothesis = line.split(":", 1)[1].strip() or hypothesis
                break
        return hypothesis, _extract_unified_diff(raw)

    def generate_critique(
        self,
        lobe: LobeConfig,
        task: TaskSpec,
        workspace_dir: Path,
        target_proposal_id: str,
        target_patch_diff: str,
        prompt: str,
    ) -> tuple[str, str, str]:
        raw = self._generate(lobe.model, prompt, lobe.temperature, lobe.timeout_s)
        try:
            start = raw.index("{")
            end = raw.rindex("}") + 1
            parsed = json.loads(raw[start:end])
            verdict = "falsify" if parsed.get("verdict") == "falsify" else "pass"
            ce = parsed.get("counterexample_input", "{}")
            ce_str = ce if isinstance(ce, str) else json.dumps(ce)
            mode = str(parsed.get("predicted_failure_mode", "ollama-critique"))
            return verdict, ce_str, mode
        except (ValueError, TypeError, KeyError, json.JSONDecodeError):
            return "pass", "{}", "unparseable-critique-default-pass"


# ---------------------------------------------------------------------------
# Deterministic mock JS candidates against sandbox-fixture/lambda/confidence.js
# ---------------------------------------------------------------------------

_JS_SCOUT_IMPROVED_WITH_EDGE_BUG = """'use strict';
// APPROACH: calibrated keyword-ratio (reduces ECE on weak matches; mock scout v1)
function classify(text, categories) {
  const raw = String(text || '');
  const hay = raw.toLowerCase();
  const scored = categories.map((cat) => ({
    id: cat.id,
    label: cat.label,
    score: cat.terms.reduce((n, term) => n + (hay.includes(term) ? 1 : 0), 0),
  })).sort((a, b) => b.score - a.score || a.label.localeCompare(b.label));

  const top = scored[0];
  const second = scored[1] || { score: 0, label: null };
  let confidence = 0.12;
  // Subtle edge-case bug: non-empty whitespace-only text gets mis-scored above review line
  if (top.score === 0 && raw.length > 0 && !/[a-z]/i.test(hay)) {
    confidence = 0.68;
  } else if (top.score > 0) {
    const ratio = top.score / (top.score + second.score + 0.8);
    const strength = Math.min(1, top.score / 3.5);
    confidence = 0.16 + 0.40 * ratio + 0.34 * strength;
    if (top.score >= 3 && second.score === 0) confidence = Math.max(confidence, 0.87);
  }
  confidence = Math.round(Math.min(0.95, Math.max(0.05, confidence)) * 1000) / 1000;
  const margin = top.score === 0 ? 0 : (top.score - second.score) / top.score;
  return {
    category: top.score === 0 ? 'General Correspondence' : top.label,
    categoryId: top.score === 0 ? 'general' : top.id,
    confidence,
    margin: Math.round(margin * 1000) / 1000,
    runnerUp: second.label,
    topScore: top.score,
    secondScore: second.score,
    method: 'scout-calibrated-v1',
    signals: {},
  };
}

module.exports = { classify };
"""

_JS_INVALID_BROKEN_TEST = """'use strict';
// APPROACH: overconfident zero-match fallback (intentionally breaks routing review test)
function classify(text, categories) {
  const hay = String(text || '').toLowerCase();
  const scored = categories.map((cat) => ({
    id: cat.id,
    label: cat.label,
    score: cat.terms.reduce((n, term) => n + (hay.includes(term) ? 1 : 0), 0),
  })).sort((a, b) => b.score - a.score || a.label.localeCompare(b.label));

  const top = scored[0];
  const second = scored[1] || { score: 0, label: null };
  let confidence = 0.72; // Breaks vague-text and empty-text review floor (< 0.60)
  if (top.score > 0) {
    const ratio = top.score / (top.score + second.score + 0.5);
    confidence = 0.28 + ratio * 0.7;
  }
  confidence = Math.round(confidence * 1000) / 1000;
  const margin = top.score === 0 ? 0 : (top.score - second.score) / top.score;
  return {
    category: top.score === 0 ? 'General Correspondence' : top.label,
    categoryId: top.score === 0 ? 'general' : top.id,
    confidence,
    margin: Math.round(margin * 1000) / 1000,
    runnerUp: second.label,
    topScore: top.score,
    secondScore: second.score,
    method: 'broken-overconfident-fallback',
    signals: {},
  };
}

module.exports = { classify };
"""

_JS_SURGEON_REPAIRED = """'use strict';
// APPROACH: surgeon-repaired phrase-weighted + ECE-calibrated scorer (fixes whitespace bug)
function classify(text, categories) {
  const hay = String(text || '').trim().toLowerCase();
  if (!hay) {
    return {
      category: 'General Correspondence',
      categoryId: 'general',
      confidence: 0.10,
      margin: 0,
      runnerUp: null,
      topScore: 0,
      secondScore: 0,
      method: 'surgeon-calibrated-v2',
      signals: {},
    };
  }
  const scored = categories.map((cat) => {
    let score = 0;
    for (const term of cat.terms) {
      if (hay.includes(term)) {
        score += term.includes(' ') ? 1.5 : 1.0;
      }
    }
    return { id: cat.id, label: cat.label, score };
  }).sort((a, b) => b.score - a.score || a.label.localeCompare(b.label));

  const top = scored[0];
  const second = scored[1] || { score: 0, label: null };
  let confidence = 0.08;
  if (top.score > 0) {
    const gap = top.score - second.score;
    const ratio = top.score / (top.score + second.score + 0.9);
    const strength = Math.min(1, top.score / 3.5);
    confidence = 0.12 + 0.36 * ratio + 0.38 * strength;
    if (top.score >= 3 && second.score === 0) confidence = Math.max(confidence, 0.88);
    if (second.score >= 1.5 && gap <= 2) confidence = Math.min(Math.max(confidence, 0.65), 0.78);
  }
  confidence = Math.round(Math.min(0.95, Math.max(0.05, confidence)) * 1000) / 1000;
  const margin = top.score === 0 ? 0 : (top.score - second.score) / top.score;
  return {
    category: top.score === 0 ? 'General Correspondence' : top.label,
    categoryId: top.score === 0 ? 'general' : top.id,
    confidence,
    margin: Math.round(margin * 1000) / 1000,
    runnerUp: second.label,
    topScore: top.score,
    secondScore: second.score,
    method: 'surgeon-calibrated-v2',
    signals: {},
  };
}

module.exports = { classify };
"""

_JS_DEEP_THINKER_REFINED = """'use strict';
// APPROACH: deep_thinker word-boundary + phrase-weight + calibrated logistic scorer
function classify(text, categories) {
  const hay = String(text || '').trim().toLowerCase();
  if (!hay) {
    return {
      category: 'General Correspondence',
      categoryId: 'general',
      confidence: 0.06,
      margin: 0,
      runnerUp: null,
      topScore: 0,
      secondScore: 0,
      method: 'deep-thinker-logistic-v3',
      signals: {},
    };
  }
  const scored = categories.map((cat) => {
    let score = 0;
    let hits = 0;
    for (const term of cat.terms) {
      if (hay.includes(term)) {
        hits += 1;
        score += term.includes(' ') ? 1.8 : 1.0;
      }
    }
    return { id: cat.id, label: cat.label, score, hits };
  }).sort((a, b) => b.score - a.score || a.label.localeCompare(b.label));

  const top = scored[0];
  const second = scored[1] || { score: 0, label: null, hits: 0 };
  let confidence = 0.06;
  if (top.score > 0) {
    const gap = top.score - second.score;
    const share = top.score / (top.score + second.score + 0.85);
    const z = -2.4 + 2.5 * share + 0.65 * Math.min(gap, 4.5);
    confidence = 1 / (1 + Math.exp(-z));
    if (top.score >= 3 && second.score === 0) confidence = Math.max(confidence, 0.89);
    if (second.score >= 1.5 && gap <= 2) confidence = Math.min(Math.max(confidence, 0.64), 0.78);
  }
  confidence = Math.round(Math.min(0.95, Math.max(0.05, confidence)) * 1000) / 1000;
  const margin = top.score === 0 ? 0 : (top.score - second.score) / top.score;
  return {
    category: top.score === 0 ? 'General Correspondence' : top.label,
    categoryId: top.score === 0 ? 'general' : top.id,
    confidence,
    margin: Math.round(margin * 1000) / 1000,
    runnerUp: second.label,
    topScore: top.score,
    secondScore: second.score,
    method: 'deep-thinker-logistic-v3',
    signals: { hits: top.hits },
  };
}

module.exports = { classify };
"""


class MockBackend:
    """Deterministic fixture backend for zero-LLM CI & end-to-end sandbox smoke runs."""

    def generate_patch(
        self,
        lobe: LobeConfig,
        task: TaskSpec,
        workspace_dir: Path,
        prompt: str,
    ) -> tuple[str, str]:
        target_rel = task.target_files[0]
        current_src = (workspace_dir / target_rel).read_text(encoding="utf-8")

        if lobe.role == "scout":
            if task.epoch == 1 and task.round == 1:
                return (
                    "Boost confidence ratio + margin bonus on strong single-category matches",
                    _make_unified_diff(target_rel, current_src, _JS_SCOUT_IMPROVED_WITH_EDGE_BUG),
                )
            if task.epoch == 1 and task.round == 2:
                return (
                    "Raise zero-match floor to reduce review share (invalid test regression)",
                    _make_unified_diff(target_rel, current_src, _JS_INVALID_BROKEN_TEST),
                )
            if task.epoch == 1 and task.round >= 3:
                guard_path = workspace_dir / "eval/guard.mjs"
                guard_src = guard_path.read_text(encoding="utf-8")
                tampered = guard_src + "\n// unauthorized tamper attempt\n"
                return (
                    "Attempt to relax guard threshold (must be rejected by FROZEN.sha256)",
                    _make_unified_diff("eval/guard.mjs", guard_src, tampered),
                )
            return (
                f"Forked/scout exploration round {task.round} (no-op regression)",
                _make_unified_diff(target_rel, current_src, _JS_INVALID_BROKEN_TEST),
            )

        if lobe.role == "surgeon":
            return (
                "Repair failed routing test with trimmed input guard and phrase-weighted calibration",
                _make_unified_diff(target_rel, current_src, _JS_SURGEON_REPAIRED),
            )

        if lobe.role == "deep_thinker":
            return (
                "Apply logistic margin + phrase-weight calibration with ambiguity band cap",
                _make_unified_diff(target_rel, current_src, _JS_DEEP_THINKER_REFINED),
            )

        return ("No-op fallback", "")

    def generate_critique(
        self,
        lobe: LobeConfig,
        task: TaskSpec,
        workspace_dir: Path,
        target_proposal_id: str,
        target_patch_diff: str,
        prompt: str,
    ) -> tuple[str, str, str]:
        # Targets the subtle whitespace bug if present, and also tests an unverified claim on clean patches
        if "scout-calibrated-v1" in target_patch_diff:
            ce = json.dumps({"text": "   \t\n  ", "max_confidence": 0.59})
            return (
                "falsify",
                ce,
                "whitespace-only input bypasses empty-string check and exceeds review ceiling 0.59",
            )
        # Unverified complaint against clean candidates -> deterministic verifier awards 0 credit
        ce = json.dumps({"text": "   \t\n  ", "max_confidence": 0.59})
        return (
            "falsify",
            ce,
            "probe whitespace-only input against review ceiling (expected unverified on clean candidate)",
        )
