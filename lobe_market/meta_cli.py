"""CLI for the Phase 2 meta-lobe: propose a PolicyPatch from a run, validate it, seeded-replay it."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .meta_lobe import (
    analyze_run,
    propose_policy_patch,
    seeded_replay_compare,
    validate_meta_patch,
)
from .policy import Policy, PolicyValidationError


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="lobe-market-meta", description=__doc__)
    ap.add_argument("--run-dir", required=True, help="Run directory containing ledger.jsonl and evictions.jsonl")
    ap.add_argument("--policy", required=True, help="Incumbent policy.json used for that run")
    ap.add_argument("--repo", required=True, help="Target repo (sandbox clone) for replay")
    ap.add_argument("--out-dir", required=True, help="Where to write patch, analysis and replay results")
    ap.add_argument("--seeds", default="1,2,3,4,5", help="Comma-separated replay seeds")
    ap.add_argument("--epochs", type=int, default=2)
    ap.add_argument("--rounds", type=int, default=3)
    args = ap.parse_args(argv)

    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    incumbent = Policy.load(Path(args.policy))
    analysis = analyze_run(Path(args.run_dir), incumbent)
    summary = analysis.summary()
    (out / "ledger_analysis.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")

    patch_data = propose_policy_patch(analysis, incumbent)
    (out / "policy_patch.json").write_text(json.dumps(patch_data, indent=2) + "\n", encoding="utf-8")
    try:
        _patch, patched = validate_meta_patch(incumbent, patch_data)
        safety = {"passed": True, "error": None}
        patched.save(out / "policy_patched.json")
    except PolicyValidationError as exc:
        safety = {"passed": False, "error": str(exc)}
        patched = None
    (out / "safety_check.json").write_text(json.dumps(safety, indent=2) + "\n", encoding="utf-8")

    print("Ledger analysis:", json.dumps(summary))
    print("Proposed PolicyPatch:", json.dumps(patch_data))
    print("Safety check:", json.dumps(safety))
    if patched is None:
        return 1

    seeds = [int(s) for s in args.seeds.split(",") if s.strip()]
    replay = seeded_replay_compare(Path(args.repo), incumbent, patched, analysis, seeds=seeds,
                                   epochs=args.epochs, rounds=args.rounds)
    replay["decision"] = "promote_patched" if replay["patched_beats_incumbent"] else "keep_incumbent"
    (out / "replay_result.json").write_text(json.dumps(replay, indent=2) + "\n", encoding="utf-8")
    for row in replay["per_seed"]:
        a, b = row["incumbent"], row["patched"]
        print(f"seed {row['seed']}: incumbent improvement {a['improvement']} / gen_s {a['simulated_generation_s']} "
              f"= {a['improvement_per_generation_s']} (malformed {a['malformed_draws']}/{a['draws']}) | "
              f"patched {b['improvement']} / {b['simulated_generation_s']} = {b['improvement_per_generation_s']} "
              f"(malformed {b['malformed_draws']}/{b['draws']})")
    print("Replay:", json.dumps({k: v for k, v in replay.items() if k != "per_seed"}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
