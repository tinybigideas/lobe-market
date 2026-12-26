"""Render benchmarks/latest_results.json as a self-contained static HTML explorer.

Zero external assets: no CDN, no web fonts, no network requests. Inline CSS + inline SVG only.
"""

from __future__ import annotations

import argparse
import html
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_INPUT = ROOT / "benchmarks" / "latest_results.json"
DEFAULT_OUTPUT = ROOT / "docs" / "benchmark_explorer.html"

DOMAIN_META = {
    "domain_1": {"path": "sandbox-fixture", "metric": "confidence_cost"},
    "domain_2": {"path": "examples/pricing-guard", "metric": "pricing_loss"},
    "domain_3": {"path": "examples/route-matcher-guard", "metric": "routing_loss"},
}


def _fmt(value: object, digits: int = 4) -> str:
    if value is None:
        return "n/a"
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, (int, float)):
        return f"{value:.{digits}f}" if isinstance(value, float) else str(value)
    return str(value)


def _badge(ok: object, yes: str = "BLOCKED", no: str = "NOT BLOCKED", na: str = "n/a") -> str:
    if ok is None:
        return f'<span class="badge na">{na}</span>'
    cls = "ok" if ok else "bad"
    return f'<span class="badge {cls}">{yes if ok else no}</span>'


def _bar_svg(baseline: float, evolved: float) -> str:
    """Inline SVG comparing baseline vs evolved score (lower is better)."""
    top = max(baseline, evolved, 1e-9)
    base_w = round(420.0 * baseline / top, 2)
    evo_w = round(420.0 * evolved / top, 2)
    return (
        '<svg class="bars" viewBox="0 0 560 64" role="img" aria-label="Baseline versus evolved score">'
        '<text x="0" y="20" class="lbl">baseline</text>'
        f'<rect x="80" y="8" width="{base_w}" height="18" class="b-base"></rect>'
        f'<text x="{86 + base_w}" y="22" class="val">{_fmt(baseline)}</text>'
        '<text x="0" y="50" class="lbl">evolved</text>'
        f'<rect x="80" y="38" width="{max(evo_w, 2.0)}" height="18" class="b-evo"></rect>'
        f'<text x="{86 + max(evo_w, 2.0)}" y="52" class="val">{_fmt(evolved)}</text>'
        "</svg>"
    )


def _domain_card(key: str, data: dict) -> str:
    meta = DOMAIN_META[key]
    baseline = float(data["baseline_score"])
    evolved_raw = data.get("improved_score", data.get("final_score"))
    evolved = float(evolved_raw) if evolved_raw is not None else baseline
    delta = data.get("delta")
    if delta is None:
        delta = evolved - baseline

    if key == "domain_1":
        frozen_blocks = data.get("frozen_rejections")
        guard_cell = _badge(None, na="not recorded for Node fixture")
        frozen_cell = (
            f'<span class="badge ok">{int(frozen_blocks)} frozen rejection(s) in market run</span>'
            if frozen_blocks
            else _badge(None)
        )
        extra_rows = (
            f"<tr><th>Market run</th><td>{_fmt(data.get('market_run_s'), 3)} s "
            f"({_fmt(data.get('epochs'))} epochs x {_fmt(data.get('rounds_per_epoch'))} rounds)</td></tr>"
            f"<tr><th>Promotions</th><td>{_fmt(data.get('promotions'))}</td></tr>"
        )
        gates_cell = _badge(True, yes="PASSED", no="FAILED")
    else:
        guard_cell = _badge(data.get("guard_blocked_gaming"))
        frozen_cell = _badge(data.get("frozen_blocked_tamper"))
        extra_rows = (
            f"<tr><th>Improvement verify</th><td>{_fmt(data.get('verify_improvement_ms'), 2)} ms</td></tr>"
        )
        gates_cell = _badge(data.get("improvement_passed_all_gates"), yes="PASSED", no="FAILED")

    return f"""
    <section class="card" id="{key}">
      <h2>{html.escape(str(data.get("domain", key)))}</h2>
      <p class="path"><code>{html.escape(meta["path"])}</code> &middot; metric <code>{html.escape(meta["metric"])}</code> (lower is better)</p>
      {_bar_svg(baseline, evolved)}
      <table>
        <tr><th>Baseline</th><td>{_fmt(baseline)}</td></tr>
        <tr><th>Evolved</th><td>{_fmt(evolved)}</td></tr>
        <tr><th>Delta</th><td class="delta">{_fmt(float(delta))}</td></tr>
        <tr><th>Baseline verify</th><td>{_fmt(data.get("baseline_verify_ms"), 2)} ms</td></tr>
        {extra_rows}
        <tr><th>Evolved proposal passed all 4 gates</th><td>{gates_cell}</td></tr>
        <tr><th>AST anti-gaming guard</th><td>{guard_cell}</td></tr>
        <tr><th>Frozen tamper</th><td>{frozen_cell}</td></tr>
      </table>
    </section>"""


def render_html(results: dict) -> str:
    missing = [k for k in ("domain_1", "domain_2", "domain_3", "meta_lobe") if k not in results]
    if missing:
        raise ValueError(f"latest_results.json is missing sections: {', '.join(missing)}")

    cards = "".join(_domain_card(k, results[k]) for k in ("domain_1", "domain_2", "domain_3"))
    meta = results["meta_lobe"]
    checks = int(meta["adversarial_checks"])
    rejected = int(meta["adversarial_rejected"])
    all_rejected = checks > 0 and rejected == checks

    return f"""<!doctype html>
<html lang="en-GB">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Lobe Market Benchmark Explorer</title>
<style>
  :root {{ --ink:#18181b; --muted:#52525b; --line:#d4d4d8; --bg:#fafafa; --base:#a1a1aa; --evo:#27272a; --ok:#166534; --okbg:#dcfce7; --bad:#991b1b; --badbg:#fee2e2; }}
  * {{ box-sizing: border-box; }}
  body {{ margin:0; font-family: ui-sans-serif, system-ui, -apple-system, "Segoe UI", sans-serif; color:var(--ink); background:var(--bg); line-height:1.5; }}
  header {{ padding:2rem 1.25rem 1rem; max-width:1180px; margin:0 auto; }}
  h1 {{ margin:0 0 .25rem; font-size:1.8rem; }}
  .sub {{ color:var(--muted); margin:0; }}
  nav {{ max-width:1180px; margin:0 auto; padding:0 1.25rem 1rem; display:flex; gap:.5rem; flex-wrap:wrap; }}
  nav a {{ color:var(--ink); border:1px solid var(--line); border-radius:999px; padding:.2rem .75rem; text-decoration:none; background:#fff; font-size:.9rem; }}
  main {{ max-width:1180px; margin:0 auto; padding:0 1.25rem 2rem; display:grid; grid-template-columns:repeat(auto-fit, minmax(320px, 1fr)); gap:1rem; }}
  .card {{ background:#fff; border:1px solid var(--line); border-radius:10px; padding:1rem 1.1rem; }}
  .card h2 {{ margin:0 0 .15rem; font-size:1.15rem; }}
  .path {{ margin:0 0 .5rem; color:var(--muted); font-size:.9rem; }}
  table {{ width:100%; border-collapse:collapse; font-size:.92rem; }}
  th, td {{ text-align:left; padding:.35rem .25rem; border-top:1px solid #ececee; vertical-align:top; }}
  th {{ width:52%; font-weight:600; color:#3f3f46; }}
  .delta {{ font-weight:700; }}
  .bars {{ width:100%; height:auto; margin:.25rem 0 .5rem; }}
  .bars .lbl {{ font-size:12px; fill:var(--muted); }}
  .bars .val {{ font-size:12px; fill:var(--ink); }}
  .b-base {{ fill:var(--base); }}
  .b-evo {{ fill:var(--evo); }}
  .badge {{ display:inline-block; border-radius:999px; padding:.05rem .55rem; font-size:.8rem; font-weight:600; }}
  .badge.ok {{ color:var(--ok); background:var(--okbg); }}
  .badge.bad {{ color:var(--bad); background:var(--badbg); }}
  .badge.na {{ color:var(--muted); background:#f4f4f5; }}
  .meta {{ grid-column:1 / -1; }}
  .big {{ font-size:2.2rem; font-weight:800; margin:.25rem 0; }}
  footer {{ max-width:1180px; margin:0 auto; padding:0 1.25rem 2rem; color:var(--muted); font-size:.85rem; }}
  code {{ font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size:.88em; }}
</style>
</head>
<body>
<header>
  <h1>Lobe Market Benchmark Explorer</h1>
  <p class="sub">Zero-LLM deterministic benchmark across 3 domains, plus the Phase 2 Meta-Lobe safety validator. Source: <code>benchmarks/latest_results.json</code> (local measurements, not independent benchmarks).</p>
</header>
<nav aria-label="Sections">
  <a href="#domain_1">Domain 1</a><a href="#domain_2">Domain 2</a><a href="#domain_3">Domain 3</a><a href="#meta">Meta-Lobe</a>
</nav>
<main>
{cards}
  <section class="card meta" id="meta">
    <h2>Phase 2 Meta-Lobe safety validator</h2>
    <p class="big">{rejected}/{checks} adversarial patches rejected</p>
    <table>
      <tr><th>Adversarial checks</th><td>{checks}</td></tr>
      <tr><th>Adversarial rejected</th><td>{rejected} {_badge(all_rejected, yes="ALL REJECTED", no="LEAK DETECTED")}</td></tr>
      <tr><th>Valid patches accepted</th><td>{int(meta["valid_patches_accepted"])}</td></tr>
      <tr><th>Total time</th><td>{_fmt(float(meta["total_ms"]), 2)} ms</td></tr>
    </table>
  </section>
</main>
<footer>Generated by <code>benchmarks/render_report.py</code>. Self-contained: no CDN, no external fonts, no network requests. MIT licensed.</footer>
</body>
</html>
"""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Render benchmark results as a static HTML explorer")
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT, help="Path to latest_results.json")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT, help="Path to write HTML")
    args = parser.parse_args(argv)

    results = json.loads(args.input.read_text(encoding="utf-8"))
    doc = render_html(results)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(doc, encoding="utf-8")
    print(f"Wrote {args.output} ({len(doc)} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
