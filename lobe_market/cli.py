"""Command-line interface for the Adversarial Lobe Market."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .backends import LobeBackend, MockBackend, OllamaBackend
from .market import LobeMarketRunner
from .policy import Policy, PolicyPatch, PolicyValidationError, apply_policy_patch
from .scaffold import scaffold_domain
from .verifier import DeterministicVerifier, load_domain_spec


def _cmd_run(args: argparse.Namespace) -> int:
    policy = Policy.load(Path(args.policy))
    backend: LobeBackend
    if args.backend == "mock":
        backend = MockBackend()
    else:
        backend = OllamaBackend(
            base_url=args.ollama_url,
            num_ctx=args.num_ctx,
            num_predict=args.num_predict,
            seed=args.seed,
        )

    runner = LobeMarketRunner(
        source_repo=Path(args.repo),
        policy=policy,
        backend=backend,
        run_dir=Path(args.run_dir),
    )
    summary = runner.run(epochs=args.epochs, rounds_per_epoch=args.rounds)
    if isinstance(backend, OllamaBackend):
        (Path(args.run_dir) / "ollama_calls.json").write_text(
            json.dumps(backend.call_log, indent=2) + "\n", encoding="utf-8"
        )

    print(f"Run {summary.run_id} complete ({summary.run_dir})")
    print(
        f"Score: {summary.initial_score:.4f} -> {summary.final_score:.4f} "
        f"(delta {summary.final_score - summary.initial_score:+.4f})"
    )
    for ep in summary.epochs:
        print(
            f"  Epoch {ep.epoch}: {ep.start_score:.4f} -> {ep.end_score:.4f} | "
            f"promoted={ep.promotions} rejected={ep.rejected_proposals} (frozen={ep.frozen_rejections}) | "
            f"falsifier verified={ep.verified_breaks} unverified={ep.unverified_claims} | "
            f"winner={ep.winner_lobe_id} evicted={ep.evicted_lobe_id} forked={ep.forked_lobe_id} ({ep.fork_mutation})"
        )
    return 0


def _cmd_verify(args: argparse.Namespace) -> int:
    verifier = DeterministicVerifier()
    score = verifier.measure_baseline(Path(args.repo))
    spec = load_domain_spec(Path(args.repo))
    print(f"All 4 deterministic gates PASSED | domain={spec.name} | {spec.metric_name}={score:.4f}")
    return 0


def _cmd_validate_policy(args: argparse.Namespace) -> int:
    try:
        policy = Policy.load(Path(args.policy))
        if args.patch:
            patch = PolicyPatch.from_dict(json.loads(Path(args.patch).read_text(encoding="utf-8")))
            updated = apply_policy_patch(policy, patch)
            print(f"PolicyPatch {patch.patch_id!r} VALID -> policy v{updated.version}")
        else:
            print(f"Policy v{policy.version} VALID ({len(policy.lobes)} lobes)")
        return 0
    except (PolicyValidationError, ValueError, KeyError) as exc:
        print(f"INVALID: {exc}", file=sys.stderr)
        return 1


def _cmd_init_domain(args: argparse.Namespace) -> int:
    out_dir = Path(args.output_dir) if args.output_dir else Path(args.name)
    try:
        created = scaffold_domain(args.name, out_dir, metric_name=args.metric, force=args.force)
    except (ValueError, FileExistsError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(f"Scaffolded frozen domain {args.name!r} at {created}")
    print(f"Next: lobe-market verify --repo {created}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="lobe-market", description="Adversarial Lobe Market")
    sub = parser.add_subparsers(dest="command", required=True)

    p_run = sub.add_parser("run", help="Run deterministic Lobe Market epochs in an isolated sandbox copy")
    p_run.add_argument("--repo", default="sandbox-fixture", help="Source target repo to clone into run workspace")
    p_run.add_argument("--policy", default="policy.json", help="Path to versioned policy.json")
    p_run.add_argument("--backend", choices=["mock", "ollama"], default="mock", help="Lobe execution backend")
    p_run.add_argument("--ollama-url", default="http://127.0.0.1:11434", help="Local Ollama HTTP API base URL")
    p_run.add_argument("--epochs", type=int, default=2, help="Number of market epochs to run")
    p_run.add_argument("--rounds", type=int, default=3, help="Rounds per epoch (defaults to 3 for quick runs)")
    p_run.add_argument("--run-dir", default="runs/latest", help="Output directory for sandbox workspace & JSONL logs")
    p_run.add_argument("--num-ctx", type=int, default=None, help="Ollama num_ctx (default: server default, often 4096)")
    p_run.add_argument("--num-predict", type=int, default=None, help="Ollama num_predict cap per lobe reply")
    p_run.add_argument("--seed", type=int, default=None, help="Ollama sampling seed")
    p_run.set_defaults(func=_cmd_run)

    p_ver = sub.add_parser("verify", help="Run all 4 deterministic gates on a target repo")
    p_ver.add_argument("--repo", default="sandbox-fixture", help="Target repo path")
    p_ver.set_defaults(func=_cmd_verify)

    p_pol = sub.add_parser("validate-policy", help="Validate policy.json and an optional Phase 2 PolicyPatch")
    p_pol.add_argument("--policy", default="policy.json", help="Path to policy.json")
    p_pol.add_argument("--patch", default=None, help="Optional path to PolicyPatch JSON")
    p_pol.set_defaults(func=_cmd_validate_policy)

    p_init = sub.add_parser(
        "init-domain",
        help="Scaffold a ready-to-run frozen deterministic Python domain for contributors",
    )
    p_init.add_argument("name", help="Domain slug (e.g. route-matcher-guard)")
    p_init.add_argument("--output-dir", "-o", default=None, help="Target directory (defaults to ./<name>)")
    p_init.add_argument("--metric", default="loss", help="Primary metric name to minimize (default: loss)")
    p_init.add_argument("--force", action="store_true", help="Overwrite an existing non-empty output directory")
    p_init.set_defaults(func=_cmd_init_domain)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
