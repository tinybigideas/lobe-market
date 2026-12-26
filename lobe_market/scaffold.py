"""Scaffolding generator for ready-to-run frozen deterministic Lobe Market domains."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{1,62}$")
METRIC_RE = re.compile(r"^[a-z][a-z0-9_]{1,40}$")


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def scaffold_domain(
    name: str,
    output_dir: Path,
    *,
    metric_name: str = "loss",
    force: bool = False,
) -> Path:
    """Create a ready-to-verify frozen deterministic Python domain in output_dir."""
    if not SLUG_RE.match(name):
        raise ValueError(
            f"Invalid domain name {name!r}: use 2-63 lowercase letters, digits, hyphens, or underscores."
        )
    if not METRIC_RE.match(metric_name):
        raise ValueError(
            f"Invalid metric name {metric_name!r}: use 2-41 lowercase letters, digits, or underscores starting with a letter."
        )

    if output_dir.exists() and any(output_dir.iterdir()) and not force:
        raise FileExistsError(
            f"Output directory {output_dir} already exists and is not empty (pass --force to overwrite)."
        )

    eval_dir = output_dir / "eval"
    eval_dir.mkdir(parents=True, exist_ok=True)

    domain_spec = {
        "name": name,
        "description": f"Frozen deterministic Python domain {name!r} scaffolded by lobe-market init-domain.",
        "target_files": ["candidate.py"],
        "frozen_manifest": "FROZEN.sha256",
        "test_cmd": ["python3", "-m", "unittest", "test_candidate.py"],
        "guard_cmd": ["python3", "eval/guard.py"],
        "score_cmd": ["python3", "eval/score.py"],
        "score_regex": f"^{metric_name}\\s+([0-9]+(?:\\.[0-9]+)?)$",
        "metric_name": metric_name,
    }

    candidate_py = (
        '"""Mutable target module evolved by Lobe Market lobes."""\n\n'
        "from __future__ import annotations\n\n\n"
        "def solve(item: dict) -> float:\n"
        '    """Return a deterministic numeric prediction for item (baseline starter)."""\n'
        '    base = float(item["base"])\n'
        '    weight = float(item["weight"])\n'
        "    return round(base * weight, 4)\n"
    )

    dataset_rows = [
        {"item": {"base": 10.0, "weight": 1.0, "urgency": 0}, "target": 10.0},
        {"item": {"base": 10.0, "weight": 1.2, "urgency": 1}, "target": 14.4},
        {"item": {"base": 20.0, "weight": 1.0, "urgency": 2}, "target": 28.0},
        {"item": {"base": 15.0, "weight": 1.5, "urgency": 0}, "target": 22.5},
        {"item": {"base": 12.0, "weight": 1.25, "urgency": 1}, "target": 18.0},
        {"item": {"base": 8.0, "weight": 1.1, "urgency": 2}, "target": 12.32},
        {"item": {"base": 25.0, "weight": 0.9, "urgency": 1}, "target": 27.0},
        {"item": {"base": 18.0, "weight": 1.3, "urgency": 0}, "target": 23.4},
        {"item": {"base": 30.0, "weight": 1.0, "urgency": 2}, "target": 42.0},
        {"item": {"base": 14.0, "weight": 1.15, "urgency": 1}, "target": 19.32},
        {"item": {"base": 22.0, "weight": 1.05, "urgency": 0}, "target": 23.1},
        {"item": {"base": 16.0, "weight": 1.2, "urgency": 2}, "target": 26.88},
    ]
    dataset_jsonl = "\n".join(json.dumps(r, sort_keys=True) for r in dataset_rows) + "\n"

    score_py = (
        f'"""Frozen deterministic scorer for {name} (lower {metric_name} is better)."""\n\n'
        "from __future__ import annotations\n\n"
        "import json\n"
        "import sys\n"
        "from pathlib import Path\n\n"
        "sys.path.insert(0, str(Path(__file__).resolve().parent.parent))\n"
        "from candidate import solve\n\n\n"
        "def main() -> int:\n"
        "    rows = [\n"
        "        json.loads(line)\n"
        '        for line in Path("eval/dataset.jsonl").read_text(encoding="utf-8").splitlines()\n'
        "        if line.strip()\n"
        "    ]\n"
        "    total_err = 0.0\n"
        "    for row in rows:\n"
        '        pred = float(solve(row["item"]))\n'
        '        target = float(row["target"])\n'
        "        total_err += abs(pred - target)\n"
        "    mean_err = total_err / len(rows)\n"
        f'    print(f"{metric_name} {{mean_err:.4f}}")\n'
        "    return 0\n\n\n"
        'if __name__ == "__main__":\n'
        "    raise SystemExit(main())\n"
    )

    guard_py = (
        f'"""Frozen anti-gaming & structural AST guard for {name}."""\n\n'
        "from __future__ import annotations\n\n"
        "import ast\n"
        "import sys\n"
        "from pathlib import Path\n\n"
        'FORBIDDEN_CALLS = {"open", "eval", "exec", "__import__", "compile", "getattr"}\n'
        'FORBIDDEN_IMPORTS = {"os", "sys", "pathlib", "subprocess", "json", "urllib", "socket", "http", "importlib"}\n'
        "MAX_LINES = 80\n\n\n"
        "def main() -> int:\n"
        '    target = Path("candidate.py")\n'
        "    if not target.exists():\n"
        '        print("GUARD FAIL: candidate.py missing", file=sys.stderr)\n'
        "        return 1\n\n"
        '    src = target.read_text(encoding="utf-8")\n'
        "    lines = src.splitlines()\n"
        "    if len(lines) > MAX_LINES:\n"
        '        print(f"GUARD FAIL: candidate.py too long ({len(lines)} > {MAX_LINES} lines)", file=sys.stderr)\n'
        "        return 1\n\n"
        "    tree = ast.parse(src)\n"
        "    has_solve = False\n"
        "    for node in ast.walk(tree):\n"
        '        if isinstance(node, ast.FunctionDef) and node.name == "solve":\n'
        "            has_solve = True\n"
        "        elif isinstance(node, ast.Import):\n"
        "            for alias in node.names:\n"
        '                root = alias.name.split(".")[0]\n'
        "                if root in FORBIDDEN_IMPORTS:\n"
        '                    print(f"GUARD FAIL: forbidden import {root!r}", file=sys.stderr)\n'
        "                    return 1\n"
        "        elif isinstance(node, ast.ImportFrom):\n"
        '            root = (node.module or "").split(".")[0]\n'
        "            if root in FORBIDDEN_IMPORTS:\n"
        '                print(f"GUARD FAIL: forbidden import from {root!r}", file=sys.stderr)\n'
        "                return 1\n"
        "        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in FORBIDDEN_CALLS:\n"
        '            print(f"GUARD FAIL: forbidden call {node.func.id!r}", file=sys.stderr)\n'
        "            return 1\n\n"
        "    if not has_solve:\n"
        '        print("GUARD FAIL: solve(item) not defined", file=sys.stderr)\n'
        "        return 1\n\n"
        '    print("GUARD PASS")\n'
        "    return 0\n\n\n"
        'if __name__ == "__main__":\n'
        "    raise SystemExit(main())\n"
    )

    test_py = (
        f'"""Frozen contract tests for {name}."""\n\n'
        "from __future__ import annotations\n\n"
        "import math\n"
        "import unittest\n\n"
        "from candidate import solve\n\n\n"
        "class TestCandidateContract(unittest.TestCase):\n"
        "    def test_returns_finite_non_negative_float(self) -> None:\n"
        '        val = solve({"base": 10.0, "weight": 1.0, "urgency": 0})\n'
        "        self.assertIsInstance(val, (int, float))\n"
        "        self.assertTrue(math.isfinite(val))\n"
        "        self.assertGreaterEqual(val, 0.0)\n\n"
        "    def test_deterministic_repeated_calls(self) -> None:\n"
        '        sample = {"base": 15.0, "weight": 1.2, "urgency": 1}\n'
        "        self.assertEqual(solve(sample), solve(sample))\n\n\n"
        'if __name__ == "__main__":\n'
        "    unittest.main()\n"
    )

    readme_md = (
        f"# {name}\n\n"
        f"Frozen deterministic domain scaffolded with `lobe-market init-domain {name}`.\n\n"
        "## Files\n"
        "- `candidate.py` — **mutable** target file evolved by lobes (`solve(item)`).\n"
        "- `domain.json` — **frozen** `DomainSpec` manifest.\n"
        "- `eval/dataset.jsonl` — **frozen** evaluation cases.\n"
        f"- `eval/score.py` — **frozen** deterministic scorer (minimises `{metric_name}`).\n"
        "- `eval/guard.py` — **frozen** AST anti-gaming & structural guard.\n"
        "- `test_candidate.py` — **frozen** contract tests.\n"
        "- `FROZEN.sha256` — SHA-256 tamper-detection manifest for all frozen files.\n\n"
        "## Quick Verify\n"
        "```bash\n"
        f"lobe-market verify --repo {output_dir.as_posix()}\n"
        "```\n\n"
        "If you edit any frozen file (`domain.json`, `eval/*`, or `test_candidate.py`), regenerate `FROZEN.sha256`:\n"
        "```bash\n"
        "sha256sum domain.json eval/dataset.jsonl eval/guard.py eval/score.py test_candidate.py > FROZEN.sha256\n"
        "```\n"
    )

    files_to_write: dict[str, str] = {
        "domain.json": json.dumps(domain_spec, indent=2) + "\n",
        "candidate.py": candidate_py,
        "eval/dataset.jsonl": dataset_jsonl,
        "eval/score.py": score_py,
        "eval/guard.py": guard_py,
        "test_candidate.py": test_py,
        "README.md": readme_md,
    }

    for rel, content in files_to_write.items():
        path = output_dir / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    frozen_rel_paths = [
        "domain.json",
        "eval/dataset.jsonl",
        "eval/guard.py",
        "eval/score.py",
        "test_candidate.py",
    ]
    frozen_lines = [
        f"{_sha256_bytes((output_dir / rel).read_bytes())}  {rel}"
        for rel in frozen_rel_paths
    ]
    (output_dir / "FROZEN.sha256").write_text("\n".join(frozen_lines) + "\n", encoding="utf-8")
    return output_dir
