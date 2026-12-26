// Scores lambda/confidence.js on the two hold-out sets (made in memory, never written to disk).
// The last number printed is the overnight metric: confidence cost, lower is better.
//   cost = 100 * (ECE + excess AURC + 3 * wrong-auto-route rate + 0.3 * review share), pooled over test + shifted.
import { createRequire } from 'node:module';
import { generate, LABELS, TEST_SEED, SHIFT_SEED } from './generate.mjs';
import { summarise } from './metrics.mjs';

const require = createRequire(import.meta.url);

export function evaluate() {
  const { CATEGORIES } = require('../lambda/classify.js');
  const { classify } = require('../lambda/confidence.js');
  const sets = { test: generate(TEST_SEED, 600), shifted: generate(SHIFT_SEED, 300, { shift: true }) };
  const t0 = Date.now();
  const result = {};
  const pooled = [];
  for (const [name, docs] of Object.entries(sets)) {
    const recs = docs.map((d) => {
      const out = classify(d.text, CATEGORIES);
      const conf = Number(out.confidence);
      return { label: d.label, pred: out.categoryId, conf, format: d.format };
    });
    pooled.push(...recs);
    result[name] = summarise(recs, LABELS);
  }
  result.pooled = summarise(pooled, LABELS);
  result.scan = summarise(pooled.filter((x) => x.format === 'scan'), LABELS);
  result.badConfidence = pooled.filter((x) => !(x.conf >= 0 && x.conf <= 1)).length;
  result.badLabels = pooled.filter((x) => !LABELS.includes(x.pred)).length;
  result.seconds = (Date.now() - t0) / 1000;
  return result;
}

if (import.meta.url === 'file://' + process.argv[1]) {
  const r = evaluate();
  const f = (v) => (typeof v === 'number' ? v.toFixed(4) : v);
  for (const k of ['test', 'shifted', 'scan', 'pooled']) {
    const s = r[k];
    console.log(k.padEnd(8), 'acc', f(s.accuracy), 'macroF1', f(s.macroF1), 'ECE', f(s.ece), 'AURC', f(s.aurc), 'eAURC', f(s.eaurc), 'brier', f(s.brier),
      'wrongAuto', f(s.wrongAutoRate), 'autoPrec', f(s.autoPrecision), 'review', f(s.reviewRate), 'caught', f(s.errorsCaughtByReview), 'cost', f(s.cost));
  }
  console.log('seconds', r.seconds.toFixed(2), 'badConfidence', r.badConfidence, 'badLabels', r.badLabels);
  console.log('confidence_cost', r.pooled.cost.toFixed(4));
}
